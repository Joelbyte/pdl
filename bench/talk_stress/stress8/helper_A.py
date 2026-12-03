"""Append break records (JSON lines from stdin) to A_lore.jsonl, validating fields."""
import json, sys, os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "A_lore.jsonl")
CATS = {"misread","wrong_subject","missing_knowledge","unknown_ok_but_bad","contradiction",
        "grammar","repetition","tone","trade","followup","other"}
KEYS = ["persona","context","said","reply","debug","problem","category","should","where"]
if len(sys.argv) > 1 and sys.argv[1] == "count":
    n = 0; by = {}
    if os.path.exists(OUT):
        for l in open(OUT):
            if l.strip():
                r = json.loads(l); n += 1; by[r["category"]] = by.get(r["category"], 0) + 1
    print(n, by); sys.exit()
n = 0
for line in sys.stdin:
    line = line.strip()
    if not line: continue
    r = json.loads(line)
    r.setdefault("persona", "lore-seeker role-player")
    assert r["category"] in CATS, r["category"]
    assert r["where"] in ("general", "brannoc"), r["where"]
    assert isinstance(r["context"], list)
    with open(OUT, "a") as f:
        f.write(json.dumps({k: r[k] for k in KEYS}, ensure_ascii=False) + "\n")
    n += 1
print("appended", n)
