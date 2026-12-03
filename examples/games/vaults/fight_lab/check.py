"""The model against the game: random fights in real rooms, random actions, every turn compared
(the hero's square and hit points, each monster's square and hit points). The model is put
back in step with the engine after each turn, so one difference does not run on.

    PDL_LLM=off python examples/games/vaults/fight_lab/check.py --fights 40 --turns 12
"""

import argparse
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import EngineFight, make_hero  # noqa: E402
from model import Mon, Room, Rules, State, actions, body, step  # noqa: E402

KINDS = ["rat", "kobold", "spider", "skeleton", "ghoul", "ogre", "wraith", "beetle", "warden"]


def place(rng, rules, room_tiles, n, hero_sq, near=4):
    taken, mons, i = {hero_sq}, [], 1
    tiles = sorted(room_tiles)
    for _ in range(200):
        if len(mons) >= n:
            break
        k = rng.choice(KINDS)
        x, y = rng.choice(tiles)
        if max(abs(x - hero_sq[0]), abs(y - hero_sq[1])) > near:
            continue
        m = Mon(100 + i, k, x, y, rng.randint(1, rules.kinds[k][0]), 1)
        sq = body(rules, m)
        if any(p not in room_tiles or p in taken for p in sq):
            continue
        taken |= set(sq)
        mons.append(m)
        i += 1
    return tuple(mons)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", default=str(HERE.parent / "vaults.lp"))
    ap.add_argument("--fights", type=int, default=30)
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--wares", type=float, default=0.5, help="the share of fights with Brannoc's special wares")
    ap.add_argument("--corwin", type=float, default=0.5, help="the share of fights with Corwin's things (plate, spear)")
    a = ap.parse_args()
    rng, rules = random.Random(a.seed), Rules()
    turns = bad = 0
    for f in range(a.fights):
        cls = ["knight", "wizard", "barbarian"][f % 3]
        depth = rng.randint(2, 5)
        ef = EngineFight(a.rules, rng.randint(0, 999), depth, cls)
        rooms = [r for r in ef.a["room"] if (r[0], r[1]) not in set(ef.a["start_cell"])]
        i, j, x0, y0, w, h = rng.choice(rooms)
        tiles = {(x, y) for x, y, ri, rj in ef.a["room_of"] if (ri, rj) == (i, j)}   # (the room's own squares: it has a shape)
        ground = {}
        for x, y, prop in ef.a["ground"]:
            ground.setdefault((x, y), set()).add(prop)
        room = Room(set(ef.a["floor"]), ground=ground)   # (ice and snow: levels.lp)
        hx, hy = rng.choice(sorted(tiles))
        level = depth
        corwin = rng.random() < a.corwin   # (Corwin's things: the knight's plate and its store, the barbarian's spear and its gifts)
        ef.far, ef.hard = (rng.randint(0, 1), rng.randint(0, 1)) if corwin and cls == "barbarian" else (0, 0)
        wares = rng.random() < a.wares   # (Brannoc's special wares)
        ef.fine = rng.randint(0, 2) if wares else 0
        hero = make_hero(cls, level, hx, hy, potions=rng.randint(0, 2), plate=corwin, spear=corwin, far=ef.far, hard=ef.hard,
                         armour_up=rng.randint(0, 2) if wares else 0, blade_fine=ef.fine, strong=rng.randint(0, 2) if wares else 0)
        hero = hero._replace(hp=rng.randint(hero.mx // 2, hero.mx), fury=rng.randint(0, 2) if cls == "barbarian" else 0,
                             store=rng.randint(0, 6) if hero.plate else 0)
        st = State(hero, place(rng, rules, tiles, rng.randint(2, 5), (hx, hy)), rng.randint(1, 50))
        for k in range(a.turns):
            if not st.mons or st.hero.hp <= 0:
                break
            ef.put(st, level)
            act = rng.choice(actions(st, rules, room))
            want, _ = step(st, act, rules, room)
            ef.turn(act)
            got = ef.state(st)
            if got is None:
                break
            turns += 1
            wm = {(m.id, m.kind, m.x, m.y, m.hp) for m in want.mons}
            gm = {(m.id, m.kind, m.x, m.y, m.hp) for m in got.mons}
            wh, gh = want.hero[1:4] + (want.hero.store, want.hero.spear_at), got.hero[1:4] + (got.hero.store, got.hero.spear_at)
            if wm != gm or wh != gh:
                bad += 1
                print(f"fight {f} ({cls}, depth {depth}) turn {k} {act}: hero model {wh} engine {gh}")
                print(f"   before: {[tuple(m) for m in st.mons]} t={st.t} hero {st.hero[1:5]}")
                print(f"   model only: {sorted(wm - gm)}   engine only: {sorted(gm - wm)}")
            st = got
    print(f"{turns} turns compared, {bad} differ")


if __name__ == "__main__":
    main()
