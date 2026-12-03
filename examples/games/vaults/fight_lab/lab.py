"""The fight lab: example fights in real rooms, played by search players, under the rules as
they are and under variants - every variant on the same fights.

    python examples/games/vaults/fight_lab/lab.py --players reckless,careful,tactical --n 4
    python examples/games/vaults/fight_lab/lab.py --players tactical --kinds ghouls,ogre \\
        --variant "no stagger: bash_stagger=False" --variant "chip 0: shield_chip=0"
    python examples/games/vaults/fight_lab/lab.py --players perfect --n 1 --by-kind
    python examples/games/vaults/fight_lab/lab.py --classes barbarian --gear "spear: spear=True" \\
        --gear "spear, long: spear=True, far=1" --gear "spear, hard: spear=True, hard=1"

A variant is "label: field=value, field=value" (Rules' fields, values as Python literals:
kinds={'rat': (8, 3)} changes the rat alone). Per player and class: fights won, lost (dead)
and stalled (out of turns), the hit points a won fight cost (of the hero's most), and turns.
"""

import argparse
import ast
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from model import Rules, over, step  # noqa: E402
from players import player  # noqa: E402
from scenarios import KINDS, fights  # noqa: E402


def variant(text):
    label, _, body = text.partition(":")
    if not body:
        label, body = text, text
    kw = {}
    for part in _split(body):
        k, _, v = part.partition("=")
        val = ast.literal_eval(v.strip())
        kw[k.strip()] = frozenset(val) if isinstance(val, set) else val   # ({'ogre', 'brannoc'}: a set of kinds)
    return label.strip(), Rules().but(**kw)


def gear(text):
    """ "label: plate=True" -> (label, {"plate": True}): Corwin's things for make_hero."""
    label, _, body = text.partition(":")
    if not body:
        label, body = text, text
    return label.strip(), {k.strip(): ast.literal_eval(v.strip()) for k, _, v in (p.partition("=") for p in _split(body))}


def _split(s):   # (on commas outside brackets)
    out, depth, cur = [], 0, ""
    for c in s:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += c
    if cur.strip():
        out.append(cur)
    return out


def play(fight, pl, rules, turns):
    st, room = fight.state, fight.room
    mx = st.hero.mx
    acts = {}
    for k in range(turns):
        if over(st):
            break
        a = pl.act(st, rules, room)
        acts[a[0]] = acts.get(a[0], 0) + 1
        st, _ = step(st, a, rules, room)
    o = over(st) or "stalled"
    return {"fight": fight.name, "kind": fight.kind, "cls": st.hero.cls, "player": pl.name, "outcome": o,
            "turns": st.t - 1, "hp_lost": (mx - max(0, st.hero.hp)) / mx, "left": len(st.mons), "acts": acts}


def table(rows, by_kind=False):
    keys = sorted({(r["variant"], r["player"]) for r in rows}, key=lambda k: (k[1], k[0]))
    for v, p in keys:
        print(f"\n{p}  ·  {v}")
        print(f"  {'hero':10} {'fights':>6} {'won':>5} {'dead':>5} {'stall':>5}   {'hp lost (won)':>13} {'turns':>6}")
        for cls in ("knight", "wizard", "barbarian"):
            rs = [r for r in rows if r["variant"] == v and r["player"] == p and r["cls"] == cls]
            if not rs:
                continue
            won = [r for r in rs if r["outcome"] == "won"]
            n = len(rs)
            pc = lambda o: 100 * sum(r["outcome"] == o for r in rs) / n
            lost = statistics.mean(r["hp_lost"] for r in won) * 100 if won else float("nan")
            tot = {}
            for r in rs:
                for k2, c in r["acts"].items():
                    tot[k2] = tot.get(k2, 0) + c
            alln = sum(tot.values()) or 1
            share = "  ".join(f"{k2} {100 * c / alln:.0f}%" for k2, c in sorted(tot.items(), key=lambda kv: -kv[1]) if k2 != "move" and c)
            print(f"  {cls:10} {n:6} {pc('won'):4.0f}% {pc('dead'):4.0f}% {pc('stalled'):4.0f}%   {lost:12.0f}% {statistics.mean(r['turns'] for r in rs):6.1f}   {share}")
        if by_kind:
            kinds = sorted({r["kind"] for r in rows}, key=list(KINDS).index)
            print("  won, by fight:  " + "  ".join(f"{k:>9}" for k in kinds))
            for cls in ("knight", "wizard", "barbarian"):
                cells = []
                for k in kinds:
                    rs = [r for r in rows if r["variant"] == v and r["player"] == p and r["cls"] == cls and r["kind"] == k]
                    cells.append(f"{100 * sum(r['outcome'] == 'won' for r in rs) / len(rs):8.0f}%" if rs else " " * 9)
                print(f"  {cls:15} " + "  ".join(cells))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--players", default="reckless,careful,tactical")
    ap.add_argument("--kinds", help="fight kinds, comma separated (all: " + ",".join(KINDS) + ")")
    ap.add_argument("--classes", default="knight,wizard,barbarian")
    ap.add_argument("--n", type=int, default=3, help="fights of each kind")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--turns", type=int, default=60)
    ap.add_argument("--level", type=int, help="the hero's level in every fight (else the fight's depth)")
    ap.add_argument("--variant", action="append", default=[], help='"label: field=value, ..."')
    ap.add_argument("--by-kind", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--gear", action="append", default=[],
                    help='Corwin\'s things, as a column of its own: "label: plate=True" or "label: spear=True, far=1" (make_hero\'s keywords)')
    a = ap.parse_args()
    variants = [("as is", Rules())] + [variant(v) for v in a.variant]
    kinds = a.kinds.split(",") if a.kinds else None
    classes = a.classes.split(",")
    gears = [("", {})] + [gear(g) for g in a.gear]
    rows, t0 = [], time.time()
    for label, rules in variants:
        for glabel, kw in gears:
            fs = fights(a.n, a.seed, kinds, classes, rules, gear=kw, level_of=(lambda d: a.level) if a.level else (lambda d: d))
            for pname in a.players.split(","):
                for cls in classes:
                    for f in fs[cls]:
                        pl = player(pname)
                        r = play(f, pl, rules, a.turns)
                        r["variant"] = label + (" + " + glabel if glabel else "")
                        rows.append(r)
    print(f"{len(rows)} fights in {time.time() - t0:.0f}s")
    table(rows, a.by_kind)
    if a.json:
        Path(a.json).write_text("\n".join(json.dumps(r) for r in rows) + "\n")


if __name__ == "__main__":
    main()
