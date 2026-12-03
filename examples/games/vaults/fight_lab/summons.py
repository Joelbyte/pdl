"""The Summon spell in the lab: the wizard's fights played on the real game (vaults.lp in the
engine - the summoned creatures are not in the lab's model), each fight once alone and once with
each of the five beside him (cast the turn before: on a square beside the door he comes in at),
the same fights for each. The wizard is played by a sim bot (sim_bots/, as vaults_sim.py plays
whole games), or stands still ("idle": a summoned creature should not win a fight on its own).

    PDL_LLM=off python examples/games/vaults/fight_lab/summons.py --n 3 --bot careful
    PDL_LLM=off python examples/games/vaults/fight_lab/summons.py --n 3 --bot idle --kinds kobolds,skeletons

Per creature: fights won, lost (dead) and stalled (out of turns), the hit points a won fight cost
the wizard (of his most), turns, and how often the creature was slain.
"""

import argparse
import importlib
import json
import random
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from engine import EngineFight, make_hero  # noqa: E402
from model import Rules, State  # noqa: E402
from scenarios import KINDS, ROOMS, _mixed, _place  # noqa: E402

SUMMONS = ("none", "ember_imp", "stone_hound", "bone_archer", "frost_wisp", "moss_troll")
MAXHP = {"ember_imp": 8, "stone_hound": 28, "bone_archer": 12, "frost_wisp": 14, "moss_troll": 40}   # (vaults.lp summon_def)
WIZARD_KINDS = ["kobolds", "spiders", "skeletons", "ghouls", "ogre", "wraiths", "mixed2", "mixed3", "mixed4"]


def plan(n, seed, kinds):
    """n fights of each kind: (name, kind, depth, room seed, door, monsters) - rooms of rooms.json
    (with the seed that made them: the engine makes the same level)."""
    rooms = json.loads(ROOMS.read_text())
    rng, rules, out = random.Random(seed), Rules(), []
    for kind in kinds:
        depth, mons = KINDS[kind]
        cands = [r for r in rooms if r["depth"] == depth and r["doors"]]
        for i in range(n):
            for _ in range(100):
                r = rng.choice(cands)
                door = tuple(rng.choice(r["doors"]))
                ks = mons if mons != "mixed" else _mixed(rng, depth)
                placed = _place(rng, rules, ks, [tuple(t) for t in r["tiles"]], door)
                if placed:
                    out.append((f"{kind}#{i}", kind, depth, r["seed"], door, placed, {tuple(p) for p in r["floor"]}))
                    break
    return out


class Idle:
    def act(self, a, cls, mem):
        return ("wait", 0, 0)


def fight(ef, f, summon, bot, turns, down=0, hp=1.0):
    name, kind, depth, _, door, mons, floor = f
    hero = make_hero("wizard", max(1, depth - down), *door)
    hero = hero._replace(hp=max(1, round(hero.mx * hp)))
    ef.put(State(hero, mons, 1), max(1, depth - down))
    e = ef.g.e
    if summon != "none":   # (cast the turn before: beside the door, on the room's side if it can)
        spots = [(door[0] + dx, door[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))]
        taken = {(m.x, m.y) for m in mons}
        sx, sy = next(p for p in spots if p in floor and p not in taken)
        e.set_facts("ally", [(summon, sx, sy, MAXHP[summon], "ally")], arity=5)
        e.set_facts("ally_stay", [(summon, 200)], arity=2)
    e.set_facts("learnt", [], arity=1)
    a = ef.g.turn(("wait", 0, 0))
    ids = {m.id for m in mons}
    mem, mx, fell, t, dmg, taken = {"rules": "new"}, hero.mx, False, 0, 0, 0
    hp0 = hero.hp
    outcome = "stalled"
    for t in range(turns):
        if a["over1"] or (a["hero1"] and a["hero1"][0][2] <= 0):
            outcome = "dead"
            break
        if not [m for m in a["mon1"] if m[0] in ids]:
            outcome = "won"
            break
        try:
            act = bot.act(a, "wizard", mem)
        except Exception as ex:   # (a bot's own bug: stalled)
            print("bot error", name, ex)
            break
        a = ef.g.turn(tuple(act))
        fell = fell or any(str(ev).startswith("s_fell") for _, ev in a["event"])
        dmg += sum(ev.args[2] for _, ev in a["event"] if str(ev).startswith("s_hit("))
        taken += sum(ev.args[-1] for _, ev in a["event"] if str(ev).split("(")[0] in ("struck", "blast", "burnt"))
    hp = a["hero1"][0][2] if a["hero1"] else 0
    return {"fight": name, "kind": kind, "summon": summon, "outcome": outcome, "turns": t, "hp_lost": (hp0 - max(0, hp)) / mx,
            "fell": fell, "dmg": dmg, "taken": taken / mx}


def table(rows):
    print(f"  {'summoned':12} {'fights':>6} {'won':>5} {'dead':>5} {'stall':>5}   {'hurt taken':>10} {'turns':>6} {'slain':>6} {'its dmg':>8}")
    for s in SUMMONS:
        rs = [r for r in rows if r["summon"] == s]
        if not rs:
            continue
        n = len(rs)
        won = [r for r in rs if r["outcome"] == "won"]
        pc = lambda o: 100 * sum(r["outcome"] == o for r in rs) / n
        lost = statistics.mean(r["taken"] for r in rs) * 100   # (the hurt the wizard took, of his most: every fight)
        slain = 100 * sum(r["fell"] for r in rs) / n
        print(f"  {s:12} {n:6} {pc('won'):4.0f}% {pc('dead'):4.0f}% {pc('stalled'):4.0f}%   {lost:12.0f}% "
              f"{statistics.mean(r['turns'] for r in rs):6.1f} {slain:5.0f}% {statistics.mean(r['dmg'] for r in rs):8.1f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", default=str(HERE.parent / "vaults.lp"))
    ap.add_argument("--bot", default="careful", help="a sim bot (sim_bots/), or idle")
    ap.add_argument("--kinds", default=",".join(WIZARD_KINDS))
    ap.add_argument("--summons", default=",".join(SUMMONS))
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--down", type=int, default=0, help="the wizard so many levels below the fight's depth (harder)")
    ap.add_argument("--hp", type=float, default=1.0, help="the share of his hit points he comes in with")
    ap.add_argument("--json")
    a = ap.parse_args()
    bot = Idle() if a.bot == "idle" else importlib.import_module(f"sim_bots.{a.bot}")
    fs = plan(a.n, a.seed, a.kinds.split(","))
    rows, t0, engines = [], time.time(), {}
    for f in fs:
        key = (f[3], f[2])
        if key not in engines:
            engines[key] = EngineFight(a.rules, f[3], f[2], "wizard")
        for s in a.summons.split(","):
            r = fight(engines[key], f, s, bot, a.turns, a.down, a.hp)
            rows.append(r)
    print(f"{len(rows)} fights in {time.time() - t0:.0f}s, bot {a.bot}")
    table(rows)
    if a.json:
        Path(a.json).write_text("\n".join(json.dumps(r) for r in rows) + "\n")


if __name__ == "__main__":
    main()
