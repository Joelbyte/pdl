"""Answer pools for a character's case memory (examples/games/vaults/talk_mem.lp): many good answers to
each class of player lines, so that what he says stays fresh.

A class is a memory group (the character's memory folder: bench/talk_memory/*.jsonl for Brannoc,
bench/talk_memory_CHAR/ for another): lines that mean the same thing, with the
topic, the topic it follows and the trust it needs. For a character (bench/talk_pools/CHAR/,
its spec.md: tone and lore):

    python bench/talk_pools.py split CHAR TOPIC... [--chunks N]
        the classes of those topics -> CHAR/classes_<k>.jsonl (one file per agent)
    (agents: players write more lines per class -> CHAR/lines_<k>.jsonl, {"group", "lines"};
     the character, roleplayed from spec.md, writes answers -> CHAR/answers_<k>.jsonl,
     {"group", "answers"}; a rater, who did not write them, rates every candidate - the old
     answers and the new - against spec.md and the lore -> CHAR/ratings_<k>.jsonl,
     {"group", "ratings": [{"text", "tone", "relevance", "novelty", "lore", "note"}]})
    python bench/talk_pools.py select CHAR [--keep 10] [--min-score 8.5]
        the pools: per class the candidates true to the lore, on the question and in tone,
        best first, near-repeats dropped -> the memory folder's pool_CHAR.jsonl (its groups take
        the place of the groups of the same name when the memory is trained:
        bench/talk_mem_train.py), and CHAR/report.md

A candidate's score: tone + relevance + novelty / 2 (each 1-5), kept when the lore holds,
relevance >= 4 and tone >= 3, and when it shares at most 60% of its words with a better one.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_lib import mem_dir  # noqa: E402

POOLS = ROOT / "bench" / "talk_pools"


def rows(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def groups(char="brannoc"):
    """The memory's groups, by name (a pool file's last: they are what is trained)."""
    out = {}
    for p in sorted(mem_dir(char).glob("*.jsonl"), key=lambda p: (p.name.startswith("pool_"), p.name)):
        for g in rows(p):
            if isinstance(g.get("group"), str):
                out[g["group"]] = g
    return out


def split(char, topics, chunks=2):
    base = {g["group"]: g for p in sorted(mem_dir(char).glob("*.jsonl")) if not p.name.startswith("pool_") for g in rows(p)
            if isinstance(g.get("group"), str)}
    pick = [g for g in base.values() if g.get("topic") in topics]
    d = POOLS / char
    d.mkdir(parents=True, exist_ok=True)
    for k in range(chunks):
        part = pick[k::chunks]
        (d / f"classes_{k}.jsonl").write_text("".join(json.dumps(g) + "\n" for g in part))
        print(f"{d / f'classes_{k}.jsonl'}: {len(part)} classes")


def words(t):
    return set(re.findall(r"[a-z']+", t.lower()))


def clean(t):
    return isinstance(t, str) and t.strip() and '"' not in t and "\\" not in t and len(t) <= 240


def select(char, keep=10, min_score=8.5):
    d = POOLS / char
    classes = {g["group"]: g for p in sorted(d.glob("classes_*.jsonl")) for g in rows(p)}
    lines = {}
    for p in sorted(d.glob("lines_*.jsonl")):
        for r in rows(p):
            lines.setdefault(r["group"], []).extend(x for x in r.get("lines", []) if clean(x))
    rated = {}
    for p in sorted(d.glob("ratings_*.jsonl")):
        for r in rows(p):
            rated.setdefault(r["group"], []).extend(r.get("ratings", []))
    out, report, sizes = [], [], []
    for name, g in classes.items():
        cands = []
        for r in rated.get(name, []):
            try:
                t, tone, rel, nov = r["text"], float(r["tone"]), float(r["relevance"]), float(r["novelty"])
            except (KeyError, TypeError, ValueError):
                continue
            if not clean(t) or not r.get("lore", False) or rel < 4 or tone < 3:
                continue
            cands.append((tone + rel + nov / 2, t))
        cands.sort(key=lambda x: -x[0])
        pool = []
        for s, t in cands:
            if s < min_score or len(pool) >= keep:
                break
            w = words(t)
            if any(len(w & words(u)) / max(1, min(len(w), len(words(u)))) > 0.6 for _, u in pool):
                continue   # (a near-repeat of a better one)
            pool.append((s, t))
        if len(pool) < 2:   # (too few good ones: the old answers stay)
            pool = [(0.0, t) for t in g["replies"]]
        seen = {x.lower() for x in g["lines"]}
        more = [x for x in lines.get(name, []) if x.lower() not in seen and not seen.add(x.lower())]
        out.append(dict(g, lines=g["lines"] + more, replies=[t for _, t in pool], scores=[round(x, 2) for x, _ in pool]))
        sizes.append(len(pool))
        report.append(f"| `{name}` | {len(g['replies'])} -> {len(pool)} | {len(g['lines'])} -> {len(g['lines']) + len(more)} | "
                      f"{pool[0][1] if pool else ''} |")
    path = mem_dir(char) / f"pool_{char}.jsonl"
    path.write_text("".join(json.dumps(g) + "\n" for g in out))
    n = len(sizes)
    (d / "report.md").write_text(
        f"# {char}: answer pools\n\n{n} classes; answers a class: {sum(len(classes[g]['replies']) for g in classes) / max(1, n):.1f}"
        f" before, {sum(sizes) / max(1, n):.1f} now (kept at most {keep}, score >= {min_score}).\n\n"
        "| class | answers | lines | best answer |\n|---|---|---|---|\n" + "\n".join(report) + "\n")
    print(f"{path}: {n} classes, {sum(sizes)} answers ({sum(sizes) / max(1, n):.1f} a class); {d / 'report.md'}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("split", "select"):
        sys.exit(__doc__)
    opt = {a[i][2:]: a[i + 1] for i in range(len(a) - 1) if a[i].startswith("--")}
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and not (i and a[i - 1].startswith("--"))]
    if a[0] == "split":
        split(pos[1], set(pos[2:]), int(opt.get("chunks", 2)))
    else:
        select(pos[1], int(opt.get("keep", 10)), float(opt.get("min-score", 8.5)))
