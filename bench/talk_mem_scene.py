"""Writes examples/games/CHAR_mem_scene.lp from a character's case memory (bench/talk_memory_CHAR/*.jsonl -
Brannoc's: bench/talk_memory/): gscene(Group, Scene) for each group with a "scene" list (it fits only those
scenes - Lydia's: wait, fight, alone, ally, part) or named in scene_*.txt (group id, then its scenes),
gdefer(Group) for the groups named in defer_*.txt (they only restate a knowledge record: the record
answers - talk_know.lp), and gdrop(Group) for those named in drop_*.txt (one id a line: replaced, or wrong).
talk_mem.lp and talk_know.lp read them.

    python bench/talk_mem_scene.py CHAR
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from talk_lib import GAMES, mem_dir  # noqa: E402


def main(char):
    D = mem_dir(char)
    OUT = GAMES / f"{char}_mem_scene.lp"
    who = char.capitalize()
    rows = [f"% {OUT.name} - which groups of {who}'s case memory fit only some scenes (gscene/2), and which",
            f"% are dropped (gdrop/1), and which only restate a knowledge record (gdefer/1): bench/talk_mem_scene.py {char} writes it."]
    extra = {}
    for f in sorted(D.glob("scene_*.txt")):   # (group id, then its scenes: lf_ally_come_with ally)
        for line in f.read_text().splitlines():
            p = line.split()
            if len(p) >= 2 and not line.startswith("#"):
                extra.setdefault(p[0], set()).update(p[1:])
    for f in sorted(D.glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                g = json.loads(line)
                for s in sorted(set(g.get("scene") or []) | extra.get(g["group"], set())):
                    rows.append(f"gscene({g['group']}, {s}).")
    for f in sorted(D.glob("defer_*.txt")):   # (groups that only restate a record: the record answers, kb/CHAR.json)
        for line in f.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                rows.append(f"gdefer({line.split()[0]}).")
    for f in sorted(D.glob("drop_*.txt")):
        for line in f.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                rows.append(f"gdrop({line.split()[0]}).")
    OUT.write_text("\n".join(dict.fromkeys(rows)) + "\n")
    print(f"wrote {OUT.name}: {sum(r.startswith('gscene') for r in rows)} scene facts, {sum(r.startswith('gdrop') for r in rows)} dropped, "
          f"{sum(r.startswith('gdefer') for r in rows)} deferring")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1])
