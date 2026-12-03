"""Rooms of real dungeons, for the lab's fights: the game's own generator (vaults.lp in the
engine) at depths 1 to 5 of a few seeds - each room with the corridor squares within five of
it, its own squares (a room has a shape: levels.lp) and its doors (the corridor square at each way
in). Written to rooms.json.

    PDL_LLM=off python examples/games/vaults/fight_lab/rooms.py --seeds 0-11
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import EngineFight  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", default=str(HERE.parent / "vaults.lp"))
    ap.add_argument("--seeds", default="0-11")
    a = ap.parse_args()
    lo, _, hi = a.seeds.partition("-")
    out = []
    for seed in range(int(lo), int(hi or lo) + 1):
        for depth in range(1, 6):
            ef = EngineFight(a.rules, seed, depth, "knight")
            floor = set(ef.a["floor"])
            npcs = {(x, y) for _, x, y in ef.a["npc"]}
            skip = set(ef.a["start_cell"]) | set(ef.a["shop_cell"])   # (the start, the shop)
            for i, j, x0, y0, w, h in ef.a["room"]:
                if (i, j) in skip:
                    continue
                rect = {(x, y) for x, y, ri, rj in ef.a["room_of"] if (ri, rj) == (i, j)}
                if rect & npcs:
                    continue
                near = {p for p in floor if min(max(abs(p[0] - x), abs(p[1] - y)) for x, y in rect) <= 5}
                doors = sorted(p for p in near - rect if any((p[0] + dx, p[1] + dy) in rect for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))))
                ground = sorted([x, y, p] for x, y, p in ef.a["ground"] if (x, y) in near)
                out.append({"seed": seed, "depth": depth, "rect": [x0, y0, w, h], "tiles": sorted(rect), "floor": sorted(near),
                            "doors": doors, "ground": ground})
    (HERE / "rooms.json").write_text(json.dumps(out))
    print(len(out), "rooms written to", HERE / "rooms.json")


if __name__ == "__main__":
    main()
