"""The heroes' attack poses, as figure facts (figures.view, between "% @poses begin" and "% @poses
end"): run it again after changing a hero's figure.

    PDL_LLM=off ~/.venvs/gpu-datalog/bin/python examples/games/vaults/vaults_poses.py

A pose is the hero at rest with the weapon arm taken away (pose_drop) and put back elsewhere: the
weapon group (blade and guard and fist, staff and hand, axe and fist) turned about the grip, scaled
(foreshortened: swung towards you) and moved to a new grip; the arm two limbs from the shoulder to
the grip, the elbow bent outwards (as long as it was). A strike also leaves a swoosh: a thin curved
segment from where the weapon was raised to where it lands, as Game & Watch shows a swing.
figures.view makes each pose a figure of its own for every base (the hero, with a torch or not)."""
import math
from pathlib import Path

from pdl.figure import load

HERE = Path(__file__).resolve().parent
FIGS = HERE / "figures.view"
BEGIN, END = "% @poses begin", "% @poses end"

SHIELD = ["shield", "shield_rim", "bend", "roundel_1", "roundel_2"] + [f"rivet_{i}" for i in range(1, 8)]
HEROES = {   # (weapon parts, grip, the weapon's tip; the arm: its parts, shoulder, radii, op, order; dropped too)
    "knight": dict(weapon=["blade", "fuller", "guard", "fist", "finger_1", "finger_2", "pommel"], grip=(21.8, 32.4), tip=(51.8, 7.2),
                   arm=["arm", "arm_fore"], shoulder=(20.5, 22.5), radii=((2.6, 2.3), (2.3, 2.1)), arm_op="fill", arm_order=(550, 560),
                   also=["elbow_cop"],
                   poses={"raise": dict(grip=(20, 17), angle=-140, scale=0.72), "strike": dict(grip=(11.5, 33.5), angle=98, scale=0.72),
                          # the shield: pulled in to brace, rammed out (speed lines behind it), raised to block
                          "brace": dict(group=SHIELD, move=(-5, 1), scale=0.94, about=(48.3, 33)),
                          "bash": dict(group=SHIELD, move=(5.5, -1), scale=1.2, about=(48.3, 33), front=True,
                                       extra=[("line", [(34, 25), (40.5, 25.4)], 0.8), ("line", [(32.5, 33), (40, 33)], 0.8),
                                              ("line", [(34, 41), (40.5, 40.6)], 0.8)]),
                          "block": dict(group=SHIELD, move=(-8, -13), scale=1.05, about=(48.3, 33))}),
    "wizard": dict(weapon=["staff", "staff_knot", "knot_hole", "gnarl_1", "gnarl_2", "hand_l", "knuckles_1", "knuckles_2"], grip=(14.6, 26.5),
                   tip=(12.6, 1.5), arm=["sleeve_l"], shoulder=(23.5, 19.5), radii=((3.1, 2.7), (2.7, 2.3)), arm_op="fill", arm_order=(210, 211),
                   also=["sleeve_l_fold"],
                   poses={"raise": dict(grip=(18, 14), angle=-55, scale=0.72), "strike": dict(grip=(11, 31), angle=165, scale=0.72),
                          # the staff bolt: the staff brought up, then levelled - a starburst at its head
                          "aim": dict(grip=(17, 24), angle=-95, scale=0.72), "cast": dict(grip=(15, 22), angle=-125, scale=0.72, burst=True)}),
    "barbarian": dict(weapon=["axe_haft", "axe_blade_l", "axe_blade_r", "axe_edge", "fist_l"], grip=(16.5, 40), tip=(8, 55),
                      arm=["arm_l", "arm_l_fore"], shoulder=(22.5, 22.5), radii=((3.0, 2.4), (2.4, 2.0)), arm_op="join", arm_order=(120, 130),
                      also=["bracer_l"],
                      poses={"raise": dict(grip=(18.5, 15), angle=-128, scale=0.72), "strike": dict(grip=(14.5, 33.5), angle=138, scale=0.72),
                             # the whirlwind: the axe out to the left, low in front, out to the right - a sweep of light round her
                             "whirl_1": dict(grip=(12, 29), angle=178, scale=0.72,
                                             extra=[("bend", (8, 44, 31, 66, 54, 44), (0.6, 1.8))]),
                             "whirl_2": dict(grip=(19, 36), angle=92, scale=0.72,
                                             extra=[("bend", (56, 40, 60, 14, 38, 6), (0.6, 1.8))]),
                             "whirl_3": dict(grip=(37, 31), angle=-4, scale=0.72,
                                             extra=[("bend", (24, 5, 2, 10, 6, 34), (0.6, 1.8))])}),
}
UPPER_LOWER = {"knight": (7.06, 5.3), "wizard": (8.2, 6.0), "barbarian": (9.4, 9.2)}   # (the arm's two lengths, at rest)


def f(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def ik(s, g, l1, l2):
    """The elbow: the arm from shoulder s to grip g, bent outwards (to the picture's left)."""
    dx, dy = g[0] - s[0], g[1] - s[1]
    d = min(max(math.hypot(dx, dy), 1e-6), l1 + l2 - 0.01)
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    ux, uy = dx / d, dy / d
    px, py = s[0] + a * ux, s[1] + a * uy
    e1, e2 = (px + h * uy, py - h * ux), (px - h * uy, py + h * ux)
    return min(e1, e2, key=lambda e: e[0])


def shape_facts(hero, pose, n, sh, T, k):
    """A part's shape, its points through T, its sizes by k."""
    out = []
    if sh[0] == "limb":
        a, b = T(sh[1:3]), T(sh[3:5])
        out.append(f"pose_limb({hero}, {pose}, {n}, {f(a[0])}, {f(a[1])}, {f(b[0])}, {f(b[1])}, {f(sh[5] * k)}, {f(sh[6] * k)}, {f(sh[7] * k)}).")
    elif sh[0] == "oval":
        c = T(sh[1:3])
        out.append(f"pose_oval({hero}, {pose}, {n}, {f(c[0])}, {f(c[1])}, {f(sh[3] * max(k, 0.85))}, {f(sh[4] * max(k, 0.85))}).")
    elif sh[0] == "bend":
        a, c, b = T(sh[1:3]), T(sh[3:5]), T(sh[5:7])
        out.append(f"pose_bend({hero}, {pose}, {n}, {f(a[0])}, {f(a[1])}, {f(c[0])}, {f(c[1])}, {f(b[0])}, {f(b[1])}, {f(sh[7] * k)}, {f(sh[8] * k)}).")
    else:
        if sh[0] == "poly" and sh[2]:
            out.append(f"pose_round({hero}, {pose}, {n}, {sh[2]}).")
        if sh[0] == "line":
            out.append(f"pose_line({hero}, {pose}, {n}, {f(max(0.4, sh[2] * k))}).")
        out += [f"pose_pt({hero}, {pose}, {n}, {j}, {f(q[0])}, {f(q[1])})." for j, q in enumerate(map(T, sh[1]))]
    return out


def pose_facts(hero, spec, figs):
    parts = {p.id: p for p in figs[hero].parts}
    g0, t0 = spec["grip"], spec["tip"]
    a0 = math.degrees(math.atan2(t0[1] - g0[1], t0[0] - g0[0]))
    out, tips = [], {}
    for pose, ps in spec["poses"].items():
        if "group" in ps:   # (a group of parts moved: the shield)
            (dx, dy), k, (ax, ay) = ps["move"], ps["scale"], ps["about"]
            T = lambda p: (ax + (p[0] - ax) * k + dx, ay + (p[1] - ay) * k + dy)
            for i in ps["group"]:
                p = parts[i]
                out.append(f"pose_part({hero}, {pose}, p_{i}, {f(p.order)}, {p.op}).")
                out += shape_facts(hero, pose, "p_" + i, p.shape, T, k)
            out += [f"pose_drop({hero}, {pose}, {i})." for i in ps["group"]]
        else:               # (the weapon turned about the grip, the arm reaching it)
            rot = math.radians(ps["angle"] - a0)
            c, s, k, g = math.cos(rot), math.sin(rot), ps["scale"], ps["grip"]
            T = lambda p: (g[0] + k * (c * (p[0] - g0[0]) - s * (p[1] - g0[1])), g[1] + k * (s * (p[0] - g0[0]) + c * (p[1] - g0[1])))
            tips[pose] = T(t0)
            for i in spec["weapon"]:
                p = parts[i]
                out.append(f"pose_part({hero}, {pose}, p_{i}, {f(p.order)}, {p.op}).")
                out += shape_facts(hero, pose, "p_" + i, p.shape, T, k)
            l1, l2 = UPPER_LOWER[hero]
            e = ik(spec["shoulder"], g, l1, l2)
            (r1, r2), (r3, r4) = spec["radii"]
            for name, (a, b), (ra, rb), o in (("p_arm", (spec["shoulder"], e), (r1, r2), spec["arm_order"][0]),
                                              ("p_arm_fore", (e, g), (r3, r4), spec["arm_order"][1])):
                out.append(f"pose_part({hero}, {pose}, {name}, {o}, {spec['arm_op']}). "
                           f"pose_limb({hero}, {pose}, {name}, {f(a[0])}, {f(a[1])}, {f(b[0])}, {f(b[1])}, {f(ra)}, {f(rb)}, 0).")
            out += [f"pose_drop({hero}, {pose}, {i})." for i in spec["weapon"] + spec["arm"] + spec["also"]]
            if ps.get("burst"):   # (a starburst at the weapon's head: short rays and a spark)
                (bx, by) = tips[pose]
                for r in range(6):
                    ang = math.radians(r * 60 + 15)
                    a, b = (bx + 1.6 * math.cos(ang), by + 1.6 * math.sin(ang)), (bx + 4.2 * math.cos(ang), by + 4.2 * math.sin(ang))
                    out.append(f"pose_part({hero}, {pose}, p_ray_{r}, 980, fill). pose_line({hero}, {pose}, p_ray_{r}, 0.7). "
                               f"pose_pt({hero}, {pose}, p_ray_{r}, 0, {f(a[0])}, {f(a[1])}). pose_pt({hero}, {pose}, p_ray_{r}, 1, {f(b[0])}, {f(b[1])}).")
                out.append(f"pose_part({hero}, {pose}, p_spark, 985, fill). pose_oval({hero}, {pose}, p_spark, {f(bx)}, {f(by)}, 1.1, 1.1).")
        for j, (kind, pts, w) in enumerate(ps.get("extra", [])):   # (motion: speed lines, a sweep)
            n = f"p_motion_{j}"
            o = 990 if ps.get("front") else 5   # (in front of all: speed lines over what they cross)
            if kind == "line":
                out.append(f"pose_part({hero}, {pose}, {n}, {o}, fill). pose_line({hero}, {pose}, {n}, {f(w)}). "
                           + " ".join(f"pose_pt({hero}, {pose}, {n}, {q}, {f(x)}, {f(y)})." for q, (x, y) in enumerate(pts)))
            else:
                (x1, y1, cx, cy, x2, y2), (ra, rb) = pts, w
                out.append(f"pose_part({hero}, {pose}, {n}, {o}, fill). pose_bend({hero}, {pose}, {n}, {x1}, {y1}, {cx}, {cy}, {x2}, {y2}, {ra}, {rb}).")
    if "raise" in tips and "strike" in tips:   # (the strike's swoosh: from the raised tip, bowing outwards, to where it lands)
        (rx, ry), (sx, sy) = tips["raise"], tips["strike"]
        cx, cy = min(rx, sx) - 9, (ry + sy) / 2
        out.append(f"pose_part({hero}, strike, p_swoosh, 5, fill). "
                   f"pose_bend({hero}, strike, p_swoosh, {f(rx)}, {f(ry)}, {f(cx)}, {f(cy)}, {f(sx)}, {f(sy)}, 0.8, 2.2).")
    return out


def main():
    figs = load(FIGS)
    facts = []
    for hero, spec in HEROES.items():
        facts.append(f"% {hero}")
        facts += pose_facts(hero, spec, figs)
    text = FIGS.read_text()
    body = BEGIN + " (vaults_poses.py writes these: the heroes' raise and strike poses)\n" + "\n".join(facts) + "\n" + END + "\n"
    if BEGIN in text:
        i, j = text.index(BEGIN), text.index(END) + len(END) + 1
        text = text[:i] + body + text[j:]
    else:
        text = text.rstrip("\n") + "\n\n" + body
    FIGS.write_text(text)
    print(f"wrote {len(facts)} pose facts into {FIGS.name}")


if __name__ == "__main__":
    main()
