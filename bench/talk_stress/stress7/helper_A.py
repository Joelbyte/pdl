#!/usr/bin/env python3
"""Append break records (JSON list on stdin) to A_lore.jsonl; 'count' arg prints stats."""
import json, sys, os, collections
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "A_lore.jsonl")
KEYS = ["persona","context","said","reply","debug","problem","category","should","where"]
if len(sys.argv) > 1 and sys.argv[1] == "count":
    rows = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
    print(len(rows), collections.Counter(r["category"] for r in rows), collections.Counter(r["where"] for r in rows))
    sys.exit()
recs = json.load(sys.stdin)
with open(OUT, "a", encoding="utf-8") as f:
    for r in recs:
        r.setdefault("persona", "lore-seeker role-player (thee/thou)")
        f.write(json.dumps({k: r[k] for k in KEYS}, ensure_ascii=False) + "\n")
print("appended", len(recs))
