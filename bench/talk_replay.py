"""Replay the breaks a stress round logged (JSON lines: context, said, reply, should; a scened
character's also scene and trust, and gfact if given): each in a fresh talk, the player's earlier
lines first, then the line that broke - what the character says now beside what it said then and
what it should have said.

    python bench/talk_replay.py DIR [--char NAME] [--grep WORD] [--changed] [--json]

    DIR       the round: a folder, or its name under the character's stress folder
              (bench/talk_stress/ for Brannoc, bench/talk_stress_NAME/ for another)
    --char    the character (default brannoc; lydia.lp for lydia ...)
    --grep    only the breaks that mention WORD
    --changed only the replies that changed
    --json    one JSON line a break ({"file", "said", "then", "now", "move", "should"}), the count
              on stderr (bench/talk_stress_lydia/replay.py's output); else text, the count last

A record's "scene" is given as the page gives it (scene/1, and the talk marked as opened), else the
character's default scene; "trust" sets the trust (at most 5); "gfact" ({key: value} or [[key,
value], ...]) the game facts, else the character's defaults (PRESETS).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from talk_chat import Character  # noqa: E402
from talk_lib import stress_dir  # noqa: E402

# per character: the player (pc/5), the scene and game facts when a record gives none, and how its
# records' context reads - "player" (every line the player's, "NAME: ..." lines the character's) or
# "mixed" (a line ending in a full stop and not a question is the character's)
PRESETS = {
    "brannoc": {"pc": ("knight", 12, 12, 50, 1), "scene": None, "gfact": [], "context": "player"},
    "lydia": {"pc": ("knight", 20, 30, 40, 3), "scene": "ally", "gfact": [("met", "lydia"), ("depth", 2)],
              "context": "mixed"},
}
DEFAULT = {"pc": ("knight", 12, 12, 50, 1), "scene": None, "gfact": [], "context": "player"}


def player_lines(ctx, char="brannoc", style="player"):
    out = []
    for c in ctx or []:
        c = str(c)
        if style == "mixed":
            if " -> " in c:
                out.append(c.split(" -> ")[0])
            elif not c.rstrip().endswith((".", "...")) or c.rstrip().endswith("?"):
                out.append(c)
            continue
        if re.match(rf"^\s*({re.escape(char)}|{re.escape(char[0])}|him|he)\s*:", c, re.I):
            continue
        c = re.sub(r"^\s*(player|you|p|me)\s*:\s*", "", c, flags=re.I)
        c = c.split(" -> ")[0].strip()
        if c:
            out.append(c)
    return out


def gfacts(r, preset):
    g = r.get("gfact")
    if isinstance(g, dict):
        return list(g.items())
    if isinstance(g, list):
        return [tuple(x) for x in g]
    return preset["gfact"]


def main():
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    char = opt("--char") or "brannoc"
    grep = (opt("--grep") or "").lower() or None
    changed_only, as_json = "--changed" in a, "--json" in a
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and not (i and a[i - 1] in ("--char", "--grep"))]
    d = Path(pos[0])
    if not d.is_dir():
        d = stress_dir(char) / pos[0]
    preset = PRESETS.get(char, DEFAULT)
    c = Character(f"{char}.lp")
    n = same = 0
    for f in sorted(d.glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if grep and grep not in json.dumps(r).lower():
                continue
            c.reset(preset["pc"])
            scene = r.get("scene") or preset["scene"]
            if scene:
                c.e.set_facts("scene", [(scene,)], arity=1)
                if "met#0" in c.e.arity:   # (as the page gives it: the talk opened, the opener shown)
                    c.e.set_facts("met#0", [(0,)], arity=1)
            elif "scene" in c.e.arity:
                c.e.set_facts("scene", [], arity=1)
            facts = gfacts(r, preset)
            if facts or "gfact" in c.e.arity:
                c.e.set_facts("gfact", facts, arity=2)
            if r.get("trust") is not None:
                c.e.set_facts("trust", [(min(5, int(r["trust"])),)], arity=1)
            for p in player_lines(r.get("context"), char, preset["context"]):
                c.say(p)
            i = c.say(r["said"])
            now = str(i["reply"][0]) if i["reply"] else ""
            n += 1
            was = str(r.get("reply", ""))
            unchanged = now.strip() == was.strip()
            same += unchanged
            if as_json:
                print(json.dumps({"file": f.name, "said": r["said"], "then": r.get("reply"), "now": now,
                                  "move": str(i["move"][0]) if i["move"] else "", "should": r.get("should")},
                                 ensure_ascii=False))
                continue
            if unchanged and changed_only:
                continue
            print(f"[{f.stem} {r.get('category')}] {r['said']}\n  was: {was[:150]}\n  now: {(now or '(nothing)')[:150]}\n"
                  f"  want: {r.get('should', '')[:150]}\n")
    if as_json:
        print(f"{n} breaks replayed, {same} unchanged", file=sys.stderr)
    else:
        print(f"{n} replayed, {same} unchanged, {n - same} changed")


if __name__ == "__main__":
    main()
