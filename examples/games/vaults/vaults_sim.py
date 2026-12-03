"""Ember Vaults played by bots: how hard is it, for each hero and each way of playing?

    python examples/games/vaults/vaults_sim.py --bot reckless --rules new --seeds 0-19 --turns 600
    python examples/games/vaults/vaults_sim.py --bot careful --rules old --cls knight --seeds 0-9
    python examples/games/vaults/vaults_sim.py --bot careful --cls barbarian --grant corwin_spear --prefer far --avoid hard

A bot is a module in examples/games/vaults/sim_bots/<name>.py with

    def act(a, cls, mem):   # -> an action tuple, e.g. ("move", 1, 0), ("wait", 0, 0), ("block", 0, -1)

a: what the game derived this turn (a dict: predicate -> sorted list of tuples, OUT below);
cls: "knight" | "wizard" | "barbarian"; mem: a dict kept for the whole game (mem["rules"] is
"old" or "new": the old rules know none of the heroes' own moves - block, bash, zap, leap,
whirl). The rules: "new" is vaults.lp; "old" is the copy from before the combat changes
(sim_rules/vaults_old.lp), or --rules-file for any other.

Every game ends won, dead, or out of turns; the summary gives for each hero: games won, dead,
the depth reached, rooms entered (distinct rooms stood in, all levels), and for the dead how
many rooms they had entered. --json writes one line a game.
"""

import argparse
import importlib
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(HERE))

from pdl.engine import Engine  # noqa: E402
from pdl.program import read_files  # noqa: E402

RULES = {"new": HERE / "vaults.lp", "old": HERE / "sim_rules" / "vaults_old.lp"}
STATE = {"hero": 7, "pack": 2, "abil": 3, "mon": 6, "taken": 1, "seen": 2, "depth": 1, "turn": 1, "over": 1,
         "cinder": 4, "portal": 4, "perk": 2, "pend": 1, "charge": 2, "food": 2, "feat": 2}
OUT = ("hero1", "pack1", "event", "mon1", "floor", "stairs", "item", "start", "depth1", "over1", "sheet", "again#0",
       "npc", "danger_sq", "threat_sq", "cinder1", "portal1", "pend1", "offer", "turn1", "room_tile", "room", "portal_at",
       "next_mouth", "portal_kind", "portal_cap", "seal_xp", "spell_left", "food1", "supplies1", "rest_bar", "shown_mon",
       "shown_item", "feat1", "ally1", "lpos1", "room_of", "start_cell", "shop_cell", "ground", "trod1",
       "owns1", "plate_store1", "spear_at1",   # (Corwin's things: Brannoc's second quest's rewards)
       "goods1")   # (Brannoc's special wares)
CLASSES = ("knight", "wizard", "barbarian")


def carried(src):
    """The state the rules carry from turn to turn: each predicate of their `:- dynamic` list with
    a next-turn version (p1) of its own - as the page carries it."""
    import re
    decl = re.search(r":- dynamic(.*?)\.\s", src, re.S).group(1)
    out = {}
    for p, n in re.findall(r"(\w+)/(\d+)", decl):
        if re.search(rf"^{p}1\(", src, re.M):
            out[p] = int(n)
    return out


class Game:
    def __init__(self, rules, seed, cls):
        src = Path(rules).read_text()
        self.state = carried(src)
        self.e = Engine(read_files([str(rules)]).text, device="cpu", unknown="error")   # (levels.lp included)
        self.out = [p for p in OUT if p.split("#")[0] in src]
        for p, n in self.state.items():
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("game", [(seed,)])
        self.e.set_facts("cls", [(cls,)], arity=1)
        self.turn(None)

    def turn(self, act):
        e = self.e
        e.set_facts("act", [act] if act else [], arity=3)
        e.set_facts("purchase", [], arity=3)
        e.run()
        self.a = {p: sorted(e.tuples(p), key=repr) for p in self.out}
        for p in OUT:
            self.a.setdefault(p, [])
        e.carry({p: p + "1" for p in self.state})
        if self.a["again#0"]:   # (down the stairs: placed by one more evaluation)
            self.turn(None)
        return self.a


def events(a, name):
    return [ev for _, ev in a["event"] if getattr(ev, "functor", ev) == name]


def room_at(a, x, y):
    for (i, j, x0, y0, w, h) in a["room"]:
        if x0 <= x < x0 + w and y0 <= y < y0 + h:
            return (i, j)
    return None


SUMMONS = ("ember_imp", "stone_hound", "bone_archer", "frost_wisp", "moss_troll")


def want_summon(a):
    """The wizard's Summon (learnt from the start: --summon): cast when it has a use left, none is
    here, and an awake monster is within six squares - the bots do not know the spell."""
    if not a["hero1"] or (a["pend1"] and a["pend1"][0][0] > 0):
        return False
    if not any(sp == "summon" and n > 0 for sp, n, _ in a["spell_left"]) or any(r[0] in SUMMONS for r in a["ally1"]):
        return False
    hx, hy = a["hero1"][0][:2]
    return any(m[5] == 1 and m[4] > 0 and max(abs(m[2] - hx), abs(m[3] - hy)) <= 6 for m in a["mon1"])


def play(bot, rules, seed, cls, turns, label, grant=(), prefer=(), avoid=(), summon=None):
    """One game. grant: Corwin's things the hero has from the start (owns/1: corwin_plate,
    corwin_spear - Brannoc's second quest's rewards); prefer / avoid: gifts taken whenever offered,
    or never while another is (the bot's own choice otherwise); summon: the wizard knows Summon
    from the start ("dice": the spell's own roll; a kind: that one each time - summon_force/1)."""
    g, mem = Game(rules, seed, cls), {"rules": label}
    if grant:
        g.e.set_facts("owns", [(i,) for i in grant], arity=1)
    calls = s_dmg = s_fell = 0
    if summon and cls == "wizard":   # (learnt as Brannoc's quest grants it: learn(summon) for the first turn.
        # Setting charge/2 here, before the first turn, left the game thinking the charges were made: the
        # wizard then had Summon alone - no lightning, heal or light - and every summon run measured that)
        g.e.set_facts("learn", [("summon",)], arity=1)
        g.e.set_facts("summon_force", [(summon,)] if summon in SUMMONS else [], arity=1)
    rooms, kills, depth, outcome, played = set(), 0, 1, "timeout", 0
    for t in range(turns):
        a = g.a
        if a["over1"]:
            break
        if a["hero1"] and a["hero1"][0][:2] != (0, 0):
            (x, y, *_), = a["hero1"]
            r = room_at(a, x, y)
            if r:
                rooms.add((depth, r))
        try:
            act = bot.act(a, cls, mem)
        except Exception as ex:   # (a bot's own bug: the game ends there, as out of turns)
            outcome = f"bot error: {ex!r}"
            break
        if act[0] == "pick" and (prefer or avoid) and a["offer"]:
            act = choose_gift(a, act, mem, prefer, avoid)
        if summon and cls == "wizard" and want_summon(a):
            act = ("summon", 0, 0)
        a = g.turn(tuple(act))
        if t == 0 and summon and cls == "wizard":
            g.e.set_facts("learn", [], arity=1)   # (a once-input: the spell is learnt now)
        played += 1
        kills += len(events(a, "slain"))
        calls += len(events(a, "summoned"))
        s_fell += len(events(a, "s_fell"))
        s_dmg += sum(ev.args[2] for ev in events(a, "s_hit"))
        if a["depth1"]:
            depth = max(depth, a["depth1"][0][0])
    a = g.a
    if a["over1"]:
        outcome = str(a["over1"][0][0])
    hp = a["hero1"][0][2] if a["hero1"] else None
    return {"cls": cls, "seed": seed, "outcome": outcome, "perks": mem.get("perks", {}), "depth": depth, "rooms": len(rooms), "kills": kills,
            "turns": played, "hp": hp, "level": a["hero1"][0][4] if a["hero1"] else None,
            "summons": calls, "summon_dmg": s_dmg, "summon_fell": s_fell}


def choose_gift(a, act, mem, prefer, avoid):
    """The gift a test of gifts wants: one preferred, if offered; else not one avoided, if another
    is offered; else the bot's (its record of its gifts, mem["perks"], put right)."""
    offers = {s: str(p) for s, p in a["offer"]}
    mine = offers.get(act[1])
    slot = next((s for s, p in sorted(offers.items()) if p in prefer), None)
    if slot is None and mine in avoid:
        slot = next((s for s, p in sorted(offers.items()) if p not in avoid), act[1])
    if slot is None or slot == act[1]:
        return act
    perks = mem.get("perks")
    if perks is not None and mine in perks:
        perks[mine] -= 1
        perks[offers[slot]] = perks.get(offers[slot], 0) + 1
    return ("pick", slot, 0)


def seeds_of(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def summary(rows):
    print(f"{'hero':10} {'games':>5} {'won':>4} {'dead':>4} {'timeout':>7} {'depth':>6} {'rooms':>6} {'rooms@death':>11} {'kills':>6} {'turns':>6}")
    for cls in CLASSES:
        rs = [r for r in rows if r["cls"] == cls]
        if not rs:
            continue
        dead = [r for r in rs if r["outcome"] == "dead"]
        mean = lambda k, xs=rs: statistics.mean(r[k] for r in xs) if xs else float("nan")
        print(f"{cls:10} {len(rs):5} {sum(r['outcome'] == 'won' for r in rs):4} {len(dead):4} "
              f"{sum(r['outcome'] not in ('won', 'dead') for r in rs):7} {mean('depth'):6.2f} {mean('rooms'):6.2f} "
              f"{mean('rooms', dead):11.2f} {mean('kills'):6.1f} {mean('turns'):6.0f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bot", required=True)
    ap.add_argument("--rules", choices=RULES, default="new")
    ap.add_argument("--rules-file")
    ap.add_argument("--cls", default="all")
    ap.add_argument("--seeds", default="0-19")
    ap.add_argument("--turns", type=int, default=600)
    ap.add_argument("--json")
    ap.add_argument("--grant", default="", help="Corwin's things from the start: corwin_plate,corwin_spear")
    ap.add_argument("--prefer", default="", help="gifts taken whenever offered (e.g. far)")
    ap.add_argument("--avoid", default="", help="gifts never taken while another is offered (e.g. hard)")
    ap.add_argument("--summon", default="", help="the wizard knows Summon from the start, cast when a foe is near: "
                    "dice (the spell's roll) or one of " + ", ".join(SUMMONS))
    a = ap.parse_args()
    split = lambda t: tuple(x for x in t.split(",") if x)
    bot = importlib.import_module(f"sim_bots.{a.bot}")
    rules = Path(a.rules_file) if a.rules_file else RULES[a.rules]
    label = "new" if "feat/2" in rules.read_text() else "old"
    rows, t0 = [], time.time()
    out = open(a.json, "w") if a.json else None
    for cls in (CLASSES if a.cls == "all" else a.cls.split(",")):
        for seed in seeds_of(a.seeds):
            r = play(bot, rules, seed, cls, a.turns, label, split(a.grant), split(a.prefer), split(a.avoid), a.summon or None)
            rows.append(r)
            if out:
                out.write(json.dumps(r) + "\n")
                out.flush()
    print(f"bot {a.bot}, rules {rules.name} ({label}), {len(rows)} games, {time.time() - t0:.0f}s")
    summary(rows)
    if a.summon:
        rs = [r for r in rows if r["cls"] == "wizard"]
        if rs:
            m = lambda k: statistics.mean(r[k] for r in rs)
            print(f"summon {a.summon}: {m('summons'):.1f} cast a game, {m('summon_dmg'):.0f} damage dealt, {m('summon_fell'):.1f} slain")


if __name__ == "__main__":
    main()
