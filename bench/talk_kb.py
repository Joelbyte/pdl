"""Compile the characters' knowledge (examples/games/vaults/kb/: world.json, <character>.json - the format
in examples/games/vaults/kb/README.md) to facts the talk program reads (examples/games/vaults/talk_know.lp).

    python bench/talk_kb.py              # world_kb.lp and every <character>_kb.lp
    python bench/talk_kb.py --check      # only check: ids, references, fields
    python bench/talk_kb.py drift CHAR    # the memory's answers whose years none of their records has
    python bench/talk_kb.py assemble CHAR # bench/talk_kb_work/CHAR_*.json (knows parts, extras) and
                                         # cls_rec_*.jsonl (memory classes -> records) -> kb/CHAR.json

Writes examples/games/vaults/world_kb.lp:
    kent(E, Kind)  kent_gender(E, G)  kent_plural(E)  kent_name(E, Word)  kent_say(E, Text)
    krec(R, Kind)  krec_about(R, E, I) (I: 0 the main one)  krec_aspect(R, A)  krec_say(R, Text)
    krec_years(R, N)  krec_age(R, Text)  krec_before(R1, R2)  krec_because(R, R2)
    krec_claimant(R, E)  krec_unknown(R, A)
and examples/games/<character>_kb.lp:
    kself(E)  ktopic(Topic, E)  kknows(R, How, Who) (How: seen, told, found, heard, own; Who: the
    teller for told, else none)  kneed_trust(R, N)  kneed_told(R, R2)  kneed_fact(R, Key, Op, Value)
    ctell(R, K, Text)  cphrase(Kind, K, Text)  creact(Id, K, Text)  creact_when(Id, Key, Op, Value)
    cagenda(R, Salience)  cagenda_when(R, Key, Op, Value)  cls_rec(Group, R, I) (a memory class, the records
    its answers tell: talk_know.lp counts them said)
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games" / "vaults"   # (Ember Vaults: its talking characters' files)
KB = GAMES / "kb"
KINDS = {"event", "fact", "claim", "legend"}
ASPECTS = {"what", "looks", "where", "when", "why", "how", "who", "fate", "strength", "weakness", "habit", "origin",
           "feeling", "advice"}
HOWS = {"seen", "found", "heard", "own"}
# names too common, or shared by two entities, to stand for one in any line: left to each character's
# own lexicon (its topic words, ktopic/2: for Brannoc "lord" is Hathe, "brother" Corwin)
LOOSE = {"first", "deep", "keep", "fire", "house", "folk", "town", "road", "coin", "water", "eye", "eyes", "hall", "levels",
         "master", "teacher", "lord", "mother", "father", "daughter", "children", "child", "trader", "shopman", "brother",
         "level", "down", "light", "door", "room", "stone", "wall", "name", "home", "man", "men", "people"}
PHRASES = {"attribute", "seen", "not_seen", "found", "heard", "own", "unknown", "ask_back", "correct", "confirm",
           "before", "after", "when", "no_more", "locked", "player_claim", "agree", "disagree",
           "already_heard", "insist", "concede"}


def atom(s):
    s = str(s)
    return s if re.fullmatch(r"[a-z][a-zA-Z0-9_]*", s) else "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def text(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


FACT = re.compile(r"^([a-z_]+)\s*(>=|<=|=|:)\s*([a-z0-9_]+)$")


def fact_parts(f):
    """A game fact condition: "depth>=3", "has:ember", "met:lydia", "kills_warden>=1"."""
    m = FACT.match(f.strip())
    if not m:
        raise ValueError(f"not a fact condition: {f!r}")
    key, op, val = m.groups()
    op = {">=": "ge", "<=": "le", "=": "eq", ":": "eq"}[op]
    return key, op, int(val) if val.isdigit() else val


class Problems(list):
    def add(self, where, what):
        self.append(f"{where}: {what}")


def check_world(w, P):
    ents = {e.get("id") for e in w.get("entities", [])}
    recs = {r.get("id") for r in w.get("records", [])}
    if len(ents) != len(w.get("entities", [])):
        P.add("world", "entity ids not unique")
    if len(recs) != len(w.get("records", [])):
        P.add("world", "record ids not unique")
    for e in w.get("entities", []):
        if not e.get("names"):
            P.add(e.get("id"), "no names")
    for r in w.get("records", []):
        rid = r.get("id")
        if r.get("kind") not in KINDS:
            P.add(rid, f"kind {r.get('kind')}")
        for a in r.get("aspect", []):
            if a not in ASPECTS:
                P.add(rid, f"aspect {a}")
        for e in r.get("about", []):
            if e not in ents:
                P.add(rid, f"about unknown entity {e}")
        for k in ("before", "after", "because"):
            for x in r.get(k, []):
                if x not in recs:
                    P.add(rid, f"{k} unknown record {x}")
        if r.get("claimant") and r["claimant"] not in ents:
            P.add(rid, f"claimant unknown {r['claimant']}")
        if not r.get("say") or r["say"][0].isupper() or r["say"].rstrip().endswith("."):
            P.add(rid, "say: a clause, no capital, no full stop")
    return ents, recs


def check_char(c, ents, recs, P):
    name = c.get("character")
    for t, e in c.get("topics", {}).items():
        if e not in ents:
            P.add(name, f"topic {t} -> unknown entity {e}")
    for k in c.get("knows", []):
        r = k.get("rec")
        if r not in recs:
            P.add(name, f"knows unknown record {r}")
        how = k.get("how", "")
        if not (how in HOWS or (how.startswith("told:") and how[5:] in ents)):
            P.add(name, f"{r}: how {how}")
        for x in k.get("needs", {}).get("told", []):
            if x not in recs:
                P.add(name, f"{r}: needs told unknown {x}")
        for f in k.get("needs", {}).get("fact", []):
            try:
                fact_parts(f)
            except ValueError as ex:
                P.add(name, f"{r}: {ex}")
        if not k.get("tell"):
            P.add(name, f"{r}: no tell")
        for t in k.get("tell", []):
            if '"' in t:
                P.add(name, f"{r}: a double quote in a tell")
    for p in c.get("phrases", {}):
        if p not in PHRASES:
            P.add(name, f"phrase {p}")
    known = {k.get("rec") for k in c.get("knows", [])}
    for a in c.get("agenda", []):
        if a.get("rec") not in known:
            P.add(name, f"agenda: {a.get('rec')} not known to it")
        for f in a.get("when", []):
            try:
                fact_parts(f)
            except ValueError as ex:
                P.add(name, f"agenda {a.get('rec')}: {ex}")
    for rx in c.get("reactions", []):
        for f in rx.get("when", []):
            try:
                fact_parts(f)
            except ValueError as ex:
                P.add(name, f"reaction {rx.get('id')}: {ex}")


def world_facts(w):
    out = ["% world_kb.lp - the world the characters talk from, as records (bench/talk_kb.py writes it from",
           "% examples/games/vaults/kb/world.json: the format in examples/games/vaults/kb/README.md)."]
    for e in w["entities"]:
        E = atom(e["id"])
        row = [f"kent({E}, {atom(e.get('kind', 'thing'))})."]
        if e.get("gender"):
            row.append(f"kent_gender({E}, {atom(e['gender'])}).")
        if e.get("plural"):
            row.append(f"kent_plural({E}).")
        row += [f"kent_name({E}, {atom(n.lower())})." for n in e.get("names", [])
                if re.fullmatch(r"[a-z][a-z'-]*", n.lower()) and n.lower() not in LOOSE]
        row.append(f"kent_say({E}, {text(e.get('say', e['id']))}).")
        out.append(" ".join(row))
    for r in w["records"]:
        R = atom(r["id"])
        row = [f"krec({R}, {atom(r['kind'])}).", f"krec_say({R}, {text(r['say'])})."]
        row += [f"krec_about({R}, {atom(e)}, {i})." for i, e in enumerate(r.get("about", []))]
        row += [f"krec_aspect({R}, {atom(a)})." for a in r.get("aspect", [])]
        when = r.get("when") or {}
        if "years_ago" in when:
            row.append(f"krec_years({R}, {int(when['years_ago'])}).")
        if "age" in when:
            row.append(f"krec_age({R}, {text(when['age'])}).")
        row += [f"krec_before({R}, {atom(x)})." for x in r.get("before", [])]
        row += [f"krec_before({atom(x)}, {R})." for x in r.get("after", [])]
        row += [f"krec_because({R}, {atom(x)})." for x in r.get("because", [])]
        if r.get("claimant"):
            row.append(f"krec_claimant({R}, {atom(r['claimant'])}).")
        row += [f"krec_unknown({R}, {atom(a)})." for a in r.get("unknown", [])]
        out.append(" ".join(row))
    return "\n".join(out) + "\n"


def char_facts(c):
    name = c["character"]
    out = [f"% {name}_kb.lp - what {name} knows of the world, how, when it will tell it, and in its own words",
           f"% (bench/talk_kb.py writes it from examples/games/vaults/kb/{name}.json; talk_know.lp reads it).",
           f"kself({atom(c['self'])})."]
    out += [f"ktopic({atom(t)}, {atom(e)})." for t, e in c.get("topics", {}).items()]
    for k in c.get("knows", []):
        R = atom(k["rec"])
        how = k["how"]
        who = how[5:] if how.startswith("told:") else "none"
        row = [f"kknows({R}, {atom('told' if how.startswith('told:') else how)}, {atom(who)})."]
        n = k.get("needs", {})
        if n.get("trust"):
            row.append(f"kneed_trust({R}, {int(n['trust'])}).")
        row += [f"kneed_told({R}, {atom(x)})." for x in n.get("told", [])]
        for f in n.get("fact", []):
            key, op, val = fact_parts(f)
            row.append(f"kneed_fact({R}, {atom(key)}, {op}, {val if isinstance(val, int) else atom(val)}).")
        row += [f"ctell({R}, {i}, {text(t)})." for i, t in enumerate(k.get("tell", []))]
        out.append(" ".join(row))
    for p, lines in c.get("phrases", {}).items():
        out.append(" ".join(f"cphrase({atom(p)}, {i}, {text(t)})." for i, t in enumerate(lines)))
    for a in c.get("agenda", []):
        R = atom(a["rec"])
        row = [f"cagenda({R}, {int(a.get('salience', 1))})."]
        for f in a.get("when", []):
            key, op, val = fact_parts(f)
            row.append(f"cagenda_when({R}, {atom(key)}, {op}, {val if isinstance(val, int) else atom(val)}).")
        out.append(" ".join(row))
    for g, rs in sorted(c.get("classes", {}).items()):
        out.append(" ".join(f"cls_rec({atom(g)}, {atom(r)}, {i})." for i, r in enumerate(rs)))
    for i, rx in enumerate(c.get("reactions", [])):
        rid = atom(rx.get("id", f"react{i}"))
        row = []
        for f in rx.get("when", []):
            key, op, val = fact_parts(f)
            row.append(f"creact_when({rid}, {atom(key)}, {op}, {val if isinstance(val, int) else atom(val)}).")
        row += [f"creact({rid}, {j}, {text(t)})." for j, t in enumerate(rx.get("lines", []))]
        out.append(" ".join(row))
    return "\n".join(out) + "\n"


NUMS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                      "sixteen seventeen eighteen nineteen twenty".split())}
NUMS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90})


def drift(char):
    """The memory's answers against the records they are linked to: a number of years said in a class's
    replies that none of its records has - what two versions of one knowledge let slip."""
    sys.path.insert(0, str(ROOT / "bench"))
    import talk_pools
    c = json.loads((KB / f"{char}.json").read_text())
    years = {r["id"]: r["when"]["years_ago"] for r in json.loads((KB / "world.json").read_text())["records"]
             if (r.get("when") or {}).get("years_ago") is not None}
    found = 0
    for name, g in talk_pools.groups(char).items():   # (the character's own memory folder)
        ys = {years[r] for r in c.get("classes", {}).get(name, []) if r in years}
        if not ys:
            continue
        for reply in g["replies"]:
            for m in re.finditer(r"\b(\d+|[a-z]+(?:-[a-z]+)?) years? (?:ago|since|back|gone)\b", reply.lower()):   # (a date)
                w = m.group(1)
                n = int(w) if w.isdigit() else sum(NUMS.get(p, -999) for p in w.split("-"))
                if n > 0 and n not in ys and not any(abs(n - y) <= 1 and "or" in reply for y in ys):
                    print(f"{name}: says {n} years; its records: {sorted(ys)}\n    {reply}")
                    found += 1
    print(f"{found} replies whose years no linked record has")


def assemble(char):
    """The parts the agents wrote -> examples/games/vaults/kb/CHAR.json."""
    work = ROOT / "bench" / "talk_kb_work"
    knows = []
    for p in sorted(work.glob(f"{char}_knows_*.json")):
        knows += json.loads(p.read_text())
    extras = json.loads((work / f"{char}_extras.json").read_text()) if (work / f"{char}_extras.json").exists() else {}
    classes = {}
    for p in sorted(work.glob("cls_rec_*.jsonl")):
        for line in p.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("recs"):
                    classes[r["group"]] = r["recs"]
    known = {k["rec"] for k in knows}
    classes = {g: [r for r in rs if r in known] for g, rs in classes.items()}
    c = {"character": char, "self": extras.get("self", char), "topics": extras.get("topics", {}), "knows": knows,
         "phrases": extras.get("phrases", {}), "agenda": [a for a in extras.get("agenda", []) if a.get("rec") in known],
         "reactions": extras.get("reactions", []), "classes": {g: rs for g, rs in classes.items() if rs}}
    (KB / f"{char}.json").write_text(json.dumps(c, indent=1, ensure_ascii=False) + "\n")
    print(f"kb/{char}.json: {len(knows)} known, {len(c['phrases'])} phrase kinds, {len(c['agenda'])} agenda, "
          f"{len(c['reactions'])} reactions, {len(c['classes'])} memory classes linked")


def main(check_only=False):
    P = Problems()
    w = json.loads((KB / "world.json").read_text())
    ents, recs = check_world(w, P)
    chars = [json.loads(p.read_text()) for p in sorted(KB.glob("*.json")) if p.name != "world.json"]
    for c in chars:
        check_char(c, ents, recs, P)
    if P:
        print(f"{len(P)} problems:\n  " + "\n  ".join(P[:60]))
        if check_only or any("unknown" in p for p in P):
            sys.exit(1)
    if check_only:
        print(f"ok: {len(ents)} entities, {len(recs)} records, {len(chars)} characters")
        return
    (GAMES / "world_kb.lp").write_text(world_facts(w))
    for c in chars:
        (GAMES / f"{c['character']}_kb.lp").write_text(char_facts(c))
    print(f"world_kb.lp: {len(ents)} entities, {len(recs)} records; "
          + ", ".join(f"{c['character']}_kb.lp: {len(c.get('knows', []))} known" for c in chars))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "assemble":
        assemble(sys.argv[2])
    elif len(sys.argv) > 2 and sys.argv[1] == "drift":
        drift(sys.argv[2])
    else:
        main("--check" in sys.argv)
