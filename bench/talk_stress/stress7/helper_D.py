"""Append break records (JSON array on stdin) to D_chaos.jsonl; 'stats' arg prints counts."""
import json, sys, os, collections
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "D_chaos.jsonl")
KEYS = ["persona", "context", "said", "reply", "debug", "problem", "category", "should", "where"]
CATS = {"misread", "wrong_subject", "missing_knowledge", "unknown_ok_but_bad", "contradiction",
        "grammar", "repetition", "tone", "trade", "followup", "other"}
if len(sys.argv) > 1 and sys.argv[1] == "stats":
    rows = [json.loads(l) for l in open(OUT)]
    print(len(rows), collections.Counter(r["category"] for r in rows).most_common(),
          collections.Counter(r["where"] for r in rows))
    sys.exit()
recs = json.load(sys.stdin)
with open(OUT, "a") as f:
    for r in recs:
        assert set(r) == set(KEYS), r
        assert r["category"] in CATS and r["where"] in ("general", "brannoc"), r
        f.write(json.dumps({k: r[k] for k in KEYS}, ensure_ascii=False) + "\n")
print("appended", len(recs))
