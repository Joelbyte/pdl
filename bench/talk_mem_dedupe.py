"""A character's case memory (bench/talk_memory_CHAR/*.jsonl - Brannoc's: bench/talk_memory/ - written by
several agents): a line said in two groups that answer it alike - the same topic before (prev) - is kept
in one group only, the first by file order (the files named in the folder's order.txt first, in that
order - Lydia's: person, fight, talk - then the rest by name; answer pools, pool_*.jsonl, are left
out: they take the place of their groups); groups whose lines are all the same (a secret's guarded and
trusted twins: bench/talk_mem_train.py) are left as they are. Read-only: it lists what it would drop;
--write rewrites the files.

    python bench/talk_mem_dedupe.py CHAR [--write]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from talk_lib import mem_dir  # noqa: E402


def main(char, write=False):
    D = mem_dir(char)
    order = (D / "order.txt").read_text().split() if (D / "order.txt").exists() else []
    files = sorted((f for f in D.glob("*.jsonl") if not f.name.startswith("pool_")),
                   key=lambda f: (order.index(f.name) if f.name in order else len(order), f.name))
    norm = lambda l: re.sub(r"[^a-z0-9 ]", "", l.lower()).strip()
    data = {f: [json.loads(x) for x in f.read_text().splitlines() if x.strip()] for f in files}
    key = lambda g: tuple(sorted(norm(l) for l in g["lines"]))
    owner, dropped = {}, 0
    for f in files:
        for g in data[f]:
            keep = []
            for l in g["lines"]:
                k = (norm(l), g.get("prev"))
                o = owner.get(k)
                if o is None or key(o) == key(g):
                    owner.setdefault(k, g)
                    keep.append(l)
                else:
                    dropped += 1
                    print(f"  {f.name}:{g['group']}: {l!r} (in {o['group']})")
            g["lines"] = keep
    small = [(f.name, g["group"], len(g["lines"])) for f in files for g in data[f] if len(g["lines"]) < 6]
    print(f"{dropped} lines dropped; groups left with fewer than 6 lines: {small}")
    if write:
        for f in files:
            f.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in data[f] if len(g["lines"]) >= 4))


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a:
        sys.exit(__doc__)
    main(a[0], "--write" in sys.argv)
