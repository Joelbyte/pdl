"""Ember Vaults' portraits as microfiche slides: the colour images PLATO IV's terminal projected
from a card of microfiche onto the back of its plasma screen.

Each portrait is one of the ink drawings in portraits/ (black ink on white, any size), set as a
plate in an old naturalist's or armourer's book: cropped to the figure, scaled into one common
frame on a cream page, with a title, a caption and the fiche's frame code. Then it is made a
projected slide: a little out of focus, grainy, dusty, darker toward its edges, seen through a
rounded aperture, with the panel's grid of dots faint across it. A monster with no drawing
gets a plate of a large question mark, in the same frame.

    python3 examples/games/vaults/vaults_slides.py          # writes slide_<name>.png beside the view,
                                                     # and the plates' facts into vaults.view
    python3 examples/games/vaults/vaults_slides.py rat      # one plate (and its bare page in /private/tmp)

The plate, its projection and the tools for taking a drawing apart are pdl/slides.py; this file
holds the game's own: its plates (SLIDES), the heroes' parts and anchors, the font (Georgia).
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[2]))   # (the repository's pdl, when it is not installed)
from pdl import slides  # noqa: E402
from pdl.slides import (INK, PAPER, SIZE, band_mask, brush, crop_box, ink_of, poly_mask,  # noqa: E402,F401
                        project, reflect_fill, silhouette, white)

DRAWINGS = HERE / "portraits"
SERIF = "/System/Library/Fonts/Supplemental/Georgia.ttf"   # (the plates' face; pdl.slides finds another if it is missing)
K = 3.6             # (pixels of the plate to a unit of the anchors' grid: the worn things' scale)


def drawing(name):
    """The drawing as ink coverage, cropped to the figure."""
    return slides.drawing(next(DRAWINGS.glob(name + ".*")))


def page(ink, title, caption, code, paper=PAPER, fill=1.0, mask=None):
    """A plate of the game's size, in its face (pdl.slides.page)."""
    return slides.page(ink, title, caption, code, paper, fill, mask, size=SIZE, font=SERIF)


def question():
    """The placeholder: a large engraved question mark (pdl.slides.question)."""
    return slides.question(SERIF)


def item_card(path, side=240):
    return slides.item_card(path, side)


# ---------------------------------------------------------------- drawings taken apart
# what a hero holds, as parts of their own: each cut from the drawing (where it lies, in the
# drawing's pixels), and what it hid drawn in - so the pack can light the part, or dim it, over
# the hero without it. A thin thing (a blade, a staff) is filled with what lies just beside it,
# reflected across its edges (lines crossing it carry on through); a large one (the shield) with
# the figure's other side, mirrored; the rest drawn in the drawing's manner (pdl.slides: poly_mask,
# band_mask, white, reflect_fill, brush, silhouette).


def barbarian_apart(grey):
    """Her great axe: the haft, the two blades, the collar, the spike. Behind the blade, her
    left boot: her right one, mirrored (it faces the other way, its shaded side inward, and
    lines up with what shows of the left); her fist, closed on nothing, inked in."""
    axe = poly_mask(grey.size, [
        [(270, 655), (294, 655), (246, 945), (218, 945)],
        [(226, 955), (205, 925), (185, 890), (175, 848), (160, 858), (140, 880), (112, 898), (88, 912), (76, 940), (78, 1000),
         (83, 1045), (96, 1085), (114, 1124), (135, 1100), (160, 1082), (185, 1074), (206, 1070)],
        [(238, 952), (262, 952), (280, 940), (300, 918), (308, 898), (318, 920), (332, 950), (342, 990), (342, 1040),
         (330, 1075), (312, 1098), (286, 1122), (270, 1100), (252, 1080), (240, 1078)],
        [(200, 1040), (250, 1040), (245, 1110), (212, 1162), (196, 1160), (198, 1110)],
        [(198, 930), (258, 930), (258, 1048), (196, 1048)]])
    bare = white(grey, axe)
    boot = Image.new("L", grey.size, 255)
    boot.paste(ImageOps.mirror(grey.crop((540, 860, 800, 1180))), (197, 855))
    where = Image.new("L", grey.size, 0)
    where.paste(255, (200, 908, 420, 1180))
    where = ImageChops.darker(where, axe.filter(ImageFilter.MaxFilter(7)))
    bare = Image.composite(boot, bare, where.filter(ImageFilter.GaussianBlur(1.5)))
    ImageDraw.Draw(bare).rectangle((188, 1076, 214, 1104), fill=255)   # (a speck of the spike, outside the mask)
    x0, y0, k = 236, 630, 6   # (her fist, closed on nothing: inked six times over, smoothed down)
    fist = bare.crop((x0, y0, x0 + 80, y0 + 70)).resize((80 * k, 70 * k), Image.LANCZOS)
    d = ImageDraw.Draw(fist)
    at = lambda pts: [((x - x0) * k, (y - y0) * k) for x, y in pts]
    ink = lambda pts, w, ends=(0.2, 0.2): brush(d, at(pts), w * k, ends)
    d.polygon(at([(258, 646), (299, 644), (302, 664), (298, 690), (256, 690), (257, 672)]), fill=255)
    ink([(255, 664), (258, 669), (265, 672), (276, 673), (287, 671), (295, 667), (300, 661), (303, 657)], 4.6, (0.9, 0.7))
    ink([(264, 651), (274, 651), (285, 653), (294, 657), (299, 662)], 3.4, (0.1, 0.9))   # (the fingertips, tucked in)
    d.polygon(at([(286, 654), (295, 657), (299, 663), (293, 661)]), fill=0)
    for x in (275, 286):   # (the curled fingers, side by side)
        ink([(x, 654), (x + 1, 664), (x + 2, 669)], 1.1, (0.4, 0.1))
    for a, b in (((283, 670), (292, 665)), ((287, 668), (296, 662)), ((291, 666), (299, 659))):
        ink([a, b], 1.0, (0.1, 0.1))   # (its shaded side)
    bare.paste(fist.resize((80, 70), Image.LANCZOS), (x0, y0))
    return bare, [("hand", "greataxe", axe)]


def wizard_apart(grey):
    """His staff: the knob and the shaft against the air (white), the shaft below his fist
    across the cloak (filled from beside it); the fist stays."""
    fist = poly_mask(grey.size, [[(452, 277), (520, 277), (519, 338), (458, 338)]], 0)
    top = poly_mask(grey.size, [[(408, 36), (474, 36), (477, 135), (458, 152), (420, 146), (408, 110)]], 5)
    top = ImageChops.subtract(ImageChops.lighter(top, band_mask(grey.size, [
        (446, 112), (447, 130), (452, 145), (459, 160), (460, 190), (464, 205), (470, 220), (473, 240), (477, 262), (480, 270)], 15)), fist)
    bare = white(grey, top)
    low = reflect_fill(bare, [(496, 336), (501, 380), (506, 415), (511, 445), (516, 475), (521, 500)], 11, keep=fist)
    return bare, [("hand", "staff", ImageChops.lighter(top, ImageChops.subtract(low, fist)))]


def knight_apart(grey):
    """His longsword (the blade across his chest, the guard, the grip and pommel below his
    fist: filled from beside them; past his shoulder, the air) and his shield: behind it his
    left arm - his right one, mirrored - with the cloak on that side."""
    A, B = (502, 393), (938, 142)   # (the sword's axis: the pommel, the point)
    L = math.hypot(B[0] - A[0], B[1] - A[1])
    D = ((B[0] - A[0]) / L, (B[1] - A[1]) / L)
    at = lambda s, t: (A[0] + D[0] * s - D[1] * t, A[1] + D[1] * s + D[0] * t)
    fist = poly_mask(grey.size, [[(540, 316), (598, 318), (602, 386), (538, 390)]], 0)
    shield = poly_mask(grey.size, [[(770, 280), (927, 200), (960, 228), (982, 278), (998, 350), (1004, 440), (999, 514),
                                    (930, 502), (877, 478), (834, 442), (800, 372), (780, 322)]], 7)
    blade, guard, grip = [at(104, 4), at(300, 3.5), at(372, 2.8)], [at(119, -56), at(119, 50)], [at(-14, 0), at(100, 0)]
    first = white(grey, shield)   # (the sword out, from beside it; the shield's place: the other side, mirrored)
    for pts, w in ((blade, 20), (guard, 8), (grip, 12)):
        reflect_fill(first, pts, w, keep=fist)
    mirror = ImageChops.offset(ImageOps.mirror(first), 2 * 690 - grey.width, 0)   # (x' = 2 x 690 - x: about his middle)
    bare = Image.composite(mirror, first, shield.filter(ImageFilter.GaussianBlur(3)))
    sword = Image.new("L", grey.size, 0)
    for pts, w in ((blade, 20), (guard, 8), (grip, 12)):   # (and the sword out again: beside it is the arm now)
        sword = ImageChops.lighter(sword, reflect_fill(bare, pts, w, keep=fist))
    tip = [at(372, 2.8), at(420, 2), at(512, 0)]
    sword = ImageChops.lighter(sword, band_mask(grey.size, tip, 20))
    bare = white(bare, ImageChops.subtract(band_mask(grey.size, tip, 20), band_mask(grey.size, blade, 20)))
    d, bp = ImageDraw.Draw(bare), bare.load()
    for s in range(372, 512, 2):   # (the shoulder's edge where the blade crossed it)
        x, y = at(s, 28)
        if bp[int(x), int(y)] < 140:
            d.line([at(s - 1, 22), at(s + 1.5, 22)], fill=0, width=3)
    return bare, [("hand", "longsword", ImageChops.subtract(sword, fist)), ("arm", "shield", shield)]

PARTS = {"barbarian": barbarian_apart, "wizard": wizard_apart, "knight": knight_apart}
PART_SLOTS = {   # (the parts each makes, for the view's facts without making them)
    "barbarian": [("hand", "greataxe")], "wizard": [("hand", "staff")], "knight": [("hand", "longsword"), ("arm", "shield")]}


def taken_apart(name):
    """A drawing and its parts: the whole, the drawing without them, and each part's slot, item
    and silhouette - all cropped alike (ink coverage; silhouettes 255 on the part)."""
    grey = Image.open(next(DRAWINGS.glob(name + ".*"))).convert("L")
    bare, parts = PARTS[name](grey)
    whole = ink_of(grey)
    box = crop_box(whole)
    return whole.crop(box), ink_of(bare).crop(box), [(slot, item, silhouette(grey, m).crop(box)) for slot, item, m in parts]


# (the spells: one plate each, cut from the course's sheet VII, portraits/spells/_sheet.webp -
# all ten kept, though a wizard begins with two)
# (food and drink: one plate each, cut from the course's sheet VIII, portraits/food/_sheet.webp)
# (the plates of an imagined course - "The Delver's Company", a lesson on those who go down and
# what they meet - as its microfiche would hold them: a title, a caption, the frame's code)
BRANNOC = ("BRANNOC ASHBY", "Keeper of the last shop before the dark.")
LYDIA = ("LYDIA", "Of Oshiren, across the sea: one bell to find, and little time.")   # (no he or she: vaults_lore.md)
SLIDES = {   # name: (drawing, title, caption, frame code, paper: Brannoc's mood in the lamp)
    "knight": ("knight", "PLATE I.  THE KNIGHT", "Sworn to a lord: longsword, mail and shield.", "FICHE 12   A1", PAPER),
    "wizard": ("wizard", "PLATE II.  THE WIZARD", "Of the old schools: staff, robe and the words.", "FICHE 12   A2", PAPER),
    "barbarian": ("barbarian", "PLATE III.  THE BARBARIAN", "Of the northern clans: great axe, fur and hide.", "FICHE 12   A3", PAPER),
    "brannoc_calm": ("brannoc", *BRANNOC, "FICHE 12   B1", PAPER),
    "brannoc_glad": ("brannoc", *BRANNOC, "FICHE 12   B2", (236, 222, 184)),
    "brannoc_cross": ("brannoc", *BRANNOC, "FICHE 12   B3", (214, 190, 170)),
    "lydia": ("lydia", *LYDIA, "FICHE 12   B4", PAPER),
    "lydia_calm": ("lydia", *LYDIA, "FICHE 12   B5", PAPER),            # (one drawing, the user's own - portraits/lydia.png;
    "lydia_glad": ("lydia", *LYDIA, "FICHE 12   B6", (236, 222, 184)),   # the mood only in the lamp, as Brannoc's)
    "lydia_cross": ("lydia", *LYDIA, "FICHE 12   B7", (214, 190, 170)),
    "rat": ("rat", "PLATE IV.  THE GIANT RAT", "Of the cellars: quick teeth, and never alone.", "FICHE 12   C1", PAPER),
    "kobold": ("kobold", "PLATE V.  THE KOBOLD", "Small and scaled and spiteful: spear and shield.", "FICHE 12   C2", PAPER),
    "portal": ("portal", "PLATE VI.  THE RIFT GATE", "Old stone, opened onto elsewhere: seal it, or more come through.", "FICHE 12   D1", PAPER),
    "spell_fireball": ("spells/fireball", "SPELL VII.1  FIREBALL", "A seed of flame, thrown: it bursts where it lands.", "FICHE 13   S1", PAPER),
    "spell_lightning": ("spells/lightning", "SPELL VII.2  LIGHTNING", "The sky's own bolt, along one line: all on it burn.", "FICHE 13   S2", PAPER),
    "spell_mend": ("spells/mend", "SPELL VII.3  MEND", "The broken made whole again, thread by bright thread.", "FICHE 13   S3", PAPER),
    "spell_heal": ("spells/heal", "SPELL VII.4  HEAL", "An open hand, and the light through it: wounds close.", "FICHE 13   S4", PAPER),
    "spell_frost": ("spells/frost", "SPELL VII.5  FROST", "Ice from the air: what it touches is slowed and stilled.", "FICHE 13   S5", PAPER),
    "spell_arcane_shield": ("spells/arcane_shield", "SPELL VII.6  ARCANE SHIELD", "A ward of force: arrows and blows turn aside.", "FICHE 13   S6", PAPER),
    "spell_poison_cloud": ("spells/poison_cloud", "SPELL VII.7  POISON CLOUD", "A green breath that lingers where it is loosed.", "FICHE 13   S7", PAPER),
    "spell_teleport": ("spells/teleport", "SPELL VII.8  TELEPORT", "A turn of the world, and you stand elsewhere.", "FICHE 13   S8", PAPER),
    "spell_summon": ("spells/summon", "SPELL VII.9  SUMMON", "A circle drawn, a name spoken: something answers.", "FICHE 13   S9", PAPER),
    "spell_darkness": ("spells/darkness", "SPELL VII.10  DARKNESS", "A hole in the light itself: none see within it.", "FICHE 13   S10", PAPER),
    "spell_light": ("spells/light", "SPELL VII.11  LIGHT", "A white star at the staff's head: small dark things flee it.", "FICHE 13   S11", PAPER),
    "food_dried_meat": ("food/dried_meat", "PLATE VIII.1  DRIED MEAT", "Strips of it on a string: it keeps for a season.", "FICHE 14   F1", PAPER),
    "food_stale_bread": ("food/stale_bread", "PLATE VIII.2  STALE BREAD", "Hard as the road, but bread is bread.", "FICHE 14   F2", PAPER),
    "food_coarse_cheese": ("food/coarse_cheese", "PLATE VIII.3  COARSE CHEESE", "A wedge off the wheel: sharp, and filling.", "FICHE 14   F3", PAPER),
    "food_salted_fish": ("food/salted_fish", "PLATE VIII.4  SALTED FISH", "Two from the coast, salted and tied.", "FICHE 14   F4", PAPER),
    "food_waterskin": ("food/waterskin", "PLATE VIII.5  WATERSKIN", "Water, in a skin worn smooth by the road.", "FICHE 14   F5", PAPER),
    "food_sausage": ("food/sausage", "PLATE VIII.6  SAUSAGE", "A string of them, smoked over beech.", "FICHE 14   F6", PAPER),
    "food_roast_game": ("food/roast_game", "PLATE VIII.7  ROAST GAME", "A haunch, still warm from the fire.", "FICHE 14   F7", PAPER),
    "food_hardtack": ("food/hardtack", "PLATE VIII.8  HARDTACK", "Biscuits that will outlast you.", "FICHE 14   F8", PAPER),
    "food_wineskin": ("food/wineskin", "PLATE VIII.9  WINESKIN", "Something to warm a cold camp.", "FICHE 14   F9", PAPER),
    "food_iron_rations": ("food/iron_rations", "PLATE VIII.10  IRON RATIONS", "A delver's week, wrapped and roped.", "FICHE 14   F10", PAPER),
    "spider": ("spider", "PLATE IX.  THE CAVE SPIDER", "Of the deep dark: eight legs, and patience.", "FICHE 12   C3", PAPER),
    "skeleton": ("skeleton", "PLATE X.  THE SKELETON", "An old archer that never laid down its bow.", "FICHE 12   C4", PAPER),
    "ghoul": ("ghoul", "PLATE XI.  THE GHOUL", "Of the old graves: long arms, and longer claws.", "FICHE 12   C5", PAPER),
    "ogre": ("ogre", "PLATE XII.  THE OGRE", "Slow to wake, slower to fall: mind the club.", "FICHE 12   C6", PAPER),
    "wraith": ("wraith", "PLATE XIII.  THE WRAITH", "A cold hood and nothing in it: its touch saps.", "FICHE 12   C7", PAPER),
    "warden": ("warden", "PLATE XIV.  THE EMBER'S WARDEN", "Set to guard the ember, and it has not slept.", "FICHE 12   C8", PAPER),
    "beetle": ("beetle", "PLATE XV.  THE FIRE BEETLE", "Glows as it creeps; strike it and stand back.", "FICHE 12   C9", PAPER),
    # (the wizard's summons: what answers the circle - each a plate of its own)
    "ember_imp": ("ember_imp", "PLATE XX.1  THE EMBER IMP", "Called from the coals: quick to bite, quicker to flee.", "FICHE 19   M1", PAPER),
    "stone_hound": ("stone_hound", "PLATE XX.2  THE STONE HOUND", "Hewn and woken: it keeps to its caller's side.", "FICHE 19   M2", PAPER),
    "bone_archer": ("bone_archer", "PLATE XX.3  THE BONE ARCHER", "Bound bones and a bow: it keeps its distance.", "FICHE 19   M3", PAPER),
    "frost_wisp": ("frost_wisp", "PLATE XX.4  THE FROST WISP", "A breath of winter: what it touches, slows.", "FICHE 19   M4", PAPER),
    "moss_troll": ("moss_troll", "PLATE XX.5  THE MOSS TROLL", "Rarely answers; when it does, the strongest fall.", "FICHE 19   M5", PAPER),
    # (the places: the room the hero stands in, or the passage - in the card beside the map when nothing faces them)
    "room_stair_up": ("rooms/stair_up", "PLATE XVII.1  THE WAY UP", "Back the way you came: the daylight is a long climb off.", "FICHE 16   R1", PAPER),
    "room_stair_down": ("rooms/stair_down", "PLATE XVII.2  THE WAY DOWN", "Steps into the dark: the deeper, the worse.", "FICHE 16   R2", PAPER),
    "room_shop": ("rooms/shop", "PLATE XVII.3  BRANNOC'S SHOP", "The last lamp before the dark: buy while you can.", "FICHE 16   R3", PAPER),
    "room_hallway": ("rooms/hallway", "PLATE XVII.4  A PASSAGE", "Cut through the rock between rooms: listen as you go.", "FICHE 16   R4", PAPER),
    "room_room": ("rooms/room", "PLATE XVII.5  A VAULT", "Bare stone and old dust: someone built this, long ago.", "FICHE 16   R5", PAPER),
    "room_ember_hall": ("rooms/ember_hall", "PLATE XVII.6  THE EMBER'S HALL", "The deepest room: the fire under the keep burns here.", "FICHE 16   R6", PAPER),
    # (the cellars' places again, a torch burning in each: shown where the game lights one)
    "room_torch_stair_up": ("rooms/stair_up_torch", "PLATE XVII.1  THE WAY UP", "A torch on the stair: someone means you to find the way out.", "FICHE 16   R1T", PAPER),
    "room_torch_stair_down": ("rooms/stair_down_torch", "PLATE XVII.2  THE WAY DOWN", "The last torch, and the dark below it.", "FICHE 16   R2T", PAPER),
    "room_torch_hallway": ("rooms/hallway_torch", "PLATE XVII.4  A PASSAGE", "Torchlight on wet stone: who keeps these burning?", "FICHE 16   R4T", PAPER),
    "room_torch_room": ("rooms/room_torch", "PLATE XVII.5  A VAULT", "A torch in its sconce: here, at least, you can see.", "FICHE 16   R5T", PAPER),
    "place_fish": ("terrain/fish", "PLATE XIX.9  A GLOWING FISH", "It carries its own light through the black water.", "FICHE 18   T9", PAPER),
    # (the worlds below the cellars: a room, a passage - levels.lp's worlds; and the terrain laid in them)
    "world_frost_caves": ("worlds/world_frost_caves", "PLATE XVIII.1  THE FROST CAVES", "Meltwater, frozen under the keep: mind your footing.", "FICHE 17   W1", PAPER),
    "world_root_forest": ("worlds/world_root_forest", "PLATE XVIII.2  THE ROOT FOREST", "Roots through the rock, and fungus glowing in the warmth.", "FICHE 17   W2", PAPER),
    "world_drowned_halls": ("worlds/world_drowned_halls", "PLATE XVIII.3  THE DROWNED HALLS", "A black lake, warm as a bath, and halls drowned in it.", "FICHE 17   W3", PAPER),
    "world_ember_hall": ("worlds/world_ember_hall", "PLATE XVIII.4  THE EMBER HALL", "Heat in the stone itself: the ember is near.", "FICHE 17   W4", PAPER),
    "passage_frost_caves": ("worlds/passage_frost_caves", "PLATE XVIII.5  AN ICE TUNNEL", "Cold breath from the dark ahead.", "FICHE 17   W5", PAPER),
    "passage_root_forest": ("worlds/passage_root_forest", "PLATE XVIII.6  A ROOT TUNNEL", "The roots go further down than you will.", "FICHE 17   W6", PAPER),
    "passage_drowned_halls": ("worlds/passage_drowned_halls", "PLATE XVIII.7  A FLOODED WAY", "Wade, and listen for what else is wading.", "FICHE 17   W7", PAPER),
    "passage_ember_hall": ("worlds/passage_ember_hall", "PLATE XVIII.8  A HOT PASSAGE", "The rock glows in its seams: keep moving.", "FICHE 17   W8", PAPER),
    "stair_up_frost_caves": ("stairs/stair_up_frost_caves", "PLATE XVIII.9  THE WAY UP", "Ice on every step: the cellars are above.", "FICHE 17   W9", PAPER),
    "stair_up_root_forest": ("stairs/stair_up_root_forest", "PLATE XVIII.10  THE WAY UP", "Up through the roots, towards the cold.", "FICHE 17   W10", PAPER),
    "stair_up_drowned_halls": ("stairs/stair_up_drowned_halls", "PLATE XVIII.11  THE WAY UP", "Steps out of the black water.", "FICHE 17   W11", PAPER),
    "stair_up_ember_hall": ("stairs/stair_up_ember_hall", "PLATE XVIII.12  THE WAY UP", "Back the way you came, if you still can.", "FICHE 17   W12", PAPER),
    "stair_down_frost_caves": ("stairs/stair_down_frost_caves", "PLATE XVIII.13  THE WAY DOWN", "Down through the ice, towards a warmth.", "FICHE 17   W13", PAPER),
    "stair_down_root_forest": ("stairs/stair_down_root_forest", "PLATE XVIII.14  THE WAY DOWN", "The roots go down, and so must you.", "FICHE 17   W14", PAPER),
    "stair_down_drowned_halls": ("stairs/stair_down_drowned_halls", "PLATE XVIII.15  THE WAY DOWN", "Below the water, the heat.", "FICHE 17   W15", PAPER),
    "aurora_frost_caves": ("worlds/aurora_frost_caves", "PLATE XVIII.16  THE NORTHERN LIGHTS", "Through a crack in the ice, the sky: cold fire over the cave.", "FICHE 17   W16", PAPER),
    "terrain_rubble": ("terrain/rubble", "PLATE XIX.1  RUBBLE", "Fallen from the vault above: there is no way through.", "FICHE 18   T1", PAPER),
    "terrain_ice": ("terrain/ice", "PLATE XIX.2  ICE", "Step on it, and it decides where you stop.", "FICHE 18   T2", PAPER),
    "terrain_snow": ("terrain/snow", "PLATE XIX.3  SNOW", "Deep and soft: every step through it is slow.", "FICHE 18   T3", PAPER),
    "terrain_tree": ("terrain/tree", "PLATE XIX.4  A CAVE TREE", "It grew without the sun: you cannot see past it.", "FICHE 18   T4", PAPER),
    "terrain_undergrowth": ("terrain/undergrowth", "PLATE XIX.5  UNDERGROWTH", "Fern and fungus, thick enough to hide in.", "FICHE 18   T5", PAPER),
    "terrain_water": ("terrain/water", "PLATE XIX.6  DEEP WATER", "Black and still, and no bottom to it.", "FICHE 18   T6", PAPER),
    "terrain_bridge": ("terrain/bridge", "PLATE XIX.7  A BRIDGE", "Narrow, and old: one at a time.", "FICHE 18   T7", PAPER),
    "terrain_lava": ("terrain/lava", "PLATE XIX.8  LAVA", "The ember's blood: do not stand beside it long.", "FICHE 18   T8", PAPER),
    "unknown": (None, "PLATE ?", "Not yet in the course: face it and see.", "FICHE 12   C0", PAPER),
}

# where the doll's worn things go on each hero's plate (the pack's view of the hero: potions on the
# belt, the gold's pouch, a finer blade's glints along the weapon, the wizard's spell stars round
# the casting hand), in pixels of the plate; the weapon in hand and the knight's shield are drawn
ANCHORS = {
    "knight": {"belt(1)": (214, 307), "belt(2)": (234, 305), "belt(3)": (274, 301), "belt(4)": (294, 299),
               "pouch": (214, 324), "glint(1)": (255, 250), "glint(2)": (315, 216), "glint(3)": (370, 186),
               "hand": (176, 296), "arm": (380, 290)},
    "wizard": {"belt(1)": (208, 344), "belt(2)": (230, 347), "belt(3)": (268, 347), "belt(4)": (290, 344),
               "pouch": (210, 372), "glint(1)": (94, 196), "glint(2)": (103, 244), "glint(3)": (124, 350),
               "hand": (110, 292), "spell(1)": (322, 150), "spell(2)": (372, 138), "spell(3)": (418, 162),
               "spell(4)": (428, 214), "spell(5)": (398, 252), "spell(6)": (346, 246)},
    "barbarian": {"belt(1)": (212, 300), "belt(2)": (236, 303), "belt(3)": (296, 303), "belt(4)": (320, 298),
                  "pouch": (230, 318), "glint(1)": (150, 432), "glint(2)": (110, 522), "glint(3)": (186, 524),
                  "hand": (165, 345)},
}


HEROES = ("knight", "wizard", "barbarian")
ITEMS = DRAWINGS / "items"   # (a drawing of a thing carried: <item>.png, the item as the view names it - made a plate)
ITEM_TEXT = {   # (each thing's plate: its title, its caption)
    "longsword": ("THE LONGSWORD", "A knight's blade: long, straight and plain."),
    "staff": ("THE QUARTERSTAFF", "Oak, and older than its bearer."),
    "greataxe": ("THE GREAT AXE", "Two hands, one swing, and room to make it."),
    "shield": ("THE KITE SHIELD", "Dented by every blow it turned."),
    "chain_mail": ("CHAIN MAIL", "Ten thousand rings, and each one counts."),
    "robes": ("THE ROBES", "Patched at the hem, and stitched with stars."),
    "potion": ("A HEALING POTION", "Bitter on the tongue: drink, and the wounds close."),
    "pouch": ("THE GOLD POUCH", "Coin for Brannoc's counter, if you live."),
    "blade": ("A FINER BLADE", "Truer steel: every blow lands the harder."),
    "ember": ("THE EMBER", "The fire under the keep, that never went out."),
    "torch": ("A TORCH", "Pitch and rag on a stick: hold it high, and see."),
    # (Brannoc's things, stolen by the kobolds: carried back to him, never used)
    "copper_coil": ("THE COPPER COIL", "From Brannoc's still: forest fruit goes in, fire comes out."),
    "cask_tap": ("THE CASK TAP", "Brass, off his ale cask: no tap, no ale."),
    "tally_book": ("THE TALLY BOOK", "Every delver's debt in it - yours too."),
    "shop_bell": ("THE SHOP BELL", "It rang over his door for twenty years."),
    "pewter_measure": ("THE HONEST MEASURE", "Stamped pewter, a true pint: his good name."),
    # (Corwin, Brannoc's brother: brought back up from below, and what he left)
    "corwin_remains": ("CORWIN'S REMAINS", "Wrapped in his cloak: carry him home."),
    "corwin_plate": ("CORWIN'S PLATE", "Old warded steel, dented: the brothers' mark on the breast."),
    "corwin_spear": ("CORWIN'S SPEAR", "Thrown true, and fetched back: it has come home."),
    # (the barbarian's armour, and Brannoc's special wares)
    "hide": ("HIDE ARMOUR", "Fur and stitched leather: it turns a claw, and keeps out the cold."),
    "armour_up": ("THE SMITH'S WORK", "Plates, rivets and straps: your armour, one step harder."),
    "strong_potion": ("A STRONG HEALING DRAUGHT", "It shines in the dark: drink, and even deep wounds close."),
    "blade_fine": ("A MASTER'S EDGE", "Stone, oil and patience: every blow bites the deeper."),
}
ITEM_ORDER = ("blade", "chain_mail", "ember", "greataxe", "longsword", "potion", "pouch", "robes", "shield", "staff", "torch",
              "copper_coil", "cask_tap", "tally_book", "shop_bell", "pewter_measure", "corwin_remains", "corwin_plate", "corwin_spear",
              "hide", "armour_up", "strong_potion", "blade_fine")
# (the things' plate numbers, PLATE XVI.n: the first eleven in the order they came, new ones after - so a new
# drawing never renumbers the others; a drawing not listed comes last)


def pack_drawing(name):
    """The hero as the pack shows it, without weapons: the drawing portraits/<name>_neutral.*
    if there is one, else the plate's own drawing with its parts taken out."""
    own = sorted(DRAWINGS.glob(name + "_neutral.*"))
    if own:
        return ink_of(Image.open(own[0]).convert("L")).crop(crop_box(ink_of(Image.open(own[0]).convert("L"))))
    return taken_apart(name)[1]


SHARED = {   # (a place's plate that is another's picture: written after that one's row)
    "room_torch_stair_up": [("room_entrance", "room_stair_up", "   % (the first level's start: its stairs, fallen in)"),
                            ("room_torch_entrance", "room_torch_stair_up", "")],
}


def write_view(facts):
    """The plates' facts into vaults.view, between its slide markers."""
    view = HERE / "vaults.view"
    slides.write_block(view, facts, note="% (written by vaults_slides.py: the portraits as projected plates)")
    print("wrote the slides' facts into", view)


def main():
    facts = []
    only = sys.argv[1:]   # (names: only those plates made, the view left alone; --rows: no plate made, the view's rows written)
    rows_only = only == ["--rows"]
    for name, (src, title, caption, code, paper) in SLIDES.items():
        facts.append(f'slide_file({name}, "slide_{name}.png"). slide_geom({name}, {SIZE[0]}, {SIZE[1]}, 0, 0, {K}).')
        for alias, of, note in SHARED.get(name, []):
            facts.append(f'slide_file({alias}, "slide_{of}.png"). slide_geom({alias}, {SIZE[0]}, {SIZE[1]}, 0, 0, {K}).{note}')
        for slot, (x, y) in ANCHORS.get(name, {}).items():
            facts.append(f"slide_anchor({name}, {slot}, {x / K:.1f}, {y / K:.1f}).")
        if name in PARTS:
            facts.append(f'slide_bare({name}, "slide_{name}_bare.png").')
            for slot, item in PART_SLOTS[name]:
                facts.append(f'slide_part({name}, {slot}, {item}, "slide_{name}_{slot}.png").')
        if only and name not in only:
            continue
        if name in PARTS:   # (the whole plate; the plate without its parts; each part, cut from the whole)
            whole, bare, parts = taken_apart(src)
            img = page(whole, title, caption, code, paper)
            full = project(img, seed=len(name))
            full.save(HERE / f"slide_{name}.png")
            img_bare, _ = page(bare, title, caption, code, paper, mask=parts[0][2])
            project(img_bare, seed=len(name)).save(HERE / f"slide_{name}_bare.png")
            for slot, item, mask in parts:
                _, placed = page(bare, title, caption, code, paper, mask=mask)
                part = full.convert("RGBA")
                part.putalpha(placed.point(lambda v: 255 if v > 60 else 0).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1)))
                part.save(HERE / f"slide_{name}_{slot}.png")
        else:
            img = page(drawing(src), title, caption, code, paper) if src else page(question(), title, caption, code, paper, 0.6)
            project(img, seed=len(name)).save(HERE / f"slide_{name}.png")
        if only:
            img.save(Path("/private/tmp") / f"plate_{name}.png")   # (the bare page, to look at)
        print("wrote", HERE / f"slide_{name}.png")
    for name in HEROES:   # (the pack's plates)
        title, caption, code = SLIDES[name][1:4]
        facts.append(f'pack_plate({name}, {name}_pack). slide_file({name}_pack, "slide_{name}_pack.png"). '
                     f'slide_geom({name}_pack, {SIZE[0]}, {SIZE[1]}, 0, 0, {K}).')
        if only and name + "_pack" not in only:
            continue
        project(page(pack_drawing(name), title, caption, code), seed=len(name) + 1).save(HERE / f"slide_{name}_pack.png")
        print("wrote", HERE / f"slide_{name}_pack.png")
    drawn = sorted(ITEMS.glob("*.*")) if ITEMS.is_dir() else []
    for k, path in enumerate(sorted(drawn, key=lambda q: (ITEM_ORDER.index(q.stem) if q.stem in ITEM_ORDER else len(ITEM_ORDER), q.stem))):   # (the things' plates: the pack's viewer
        name = "item_" + path.stem                                                   # projects one when it is chosen)
        facts.append(f'slide_file({name}, "slide_{name}.png"). slide_geom({name}, {SIZE[0]}, {SIZE[1]}, 0, 0, {K}).')
        if only and "items" not in only:
            continue
        label, caption = ITEM_TEXT.get(path.stem, (path.stem.replace("_", " ").upper(), "Carried into the vaults."))
        title = f"PLATE XVI.{k + 1}  " + label
        project(page(drawing("items/" + path.stem), title, caption, f"FICHE 15   I{k + 1}"), seed=k + 3).save(HERE / f"slide_{name}.png")
        print("wrote", HERE / f"slide_{name}.png")
    if not only or rows_only:
        write_view(facts)


if __name__ == "__main__":
    main()
