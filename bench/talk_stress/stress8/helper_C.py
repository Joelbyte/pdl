#!/usr/bin/env python3
"""Append break records (JSON lines) for stress8 persona C (trade).
Usage: helper_C.py < records.json   (a JSON list of records, persona filled in)
       helper_C.py --count           (summarize file)"""
import json, sys, os, collections
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "C_trade.jsonl")
PERSONA = "customer mixing trade with talk"
KEYS = ["persona","context","said","reply","debug","problem","category","should","where"]
CATS = {"misread","wrong_subject","missing_knowledge","unknown_ok_but_bad","contradiction",
        "grammar","repetition","tone","trade","followup","other"}
if len(sys.argv) > 1 and sys.argv[1] == "--count":
    rows = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
    print(len(rows)); print(collections.Counter(r["category"] for r in rows))
    print(collections.Counter(r["where"] for r in rows)); sys.exit()
recs = json.load(sys.stdin)
with open(OUT, "a", encoding="utf-8") as f:
    for r in recs:
        r.setdefault("persona", PERSONA)
        assert r["category"] in CATS, r["category"]
        assert r["where"] in ("general","brannoc")
        f.write(json.dumps({k: r[k] for k in KEYS}, ensure_ascii=False) + "\n")
print("appended", len(recs))
