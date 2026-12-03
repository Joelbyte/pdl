#!/usr/bin/env python3
"""Append break records (JSON lines) to C_trade.jsonl. Usage: helper_C.py < records.json (a JSON list)."""
import json, sys, os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "C_trade.jsonl")
CATS = {"misread","wrong_subject","missing_knowledge","unknown_ok_but_bad","contradiction",
        "grammar","repetition","tone","trade","followup","other"}
PERSONA = "customer mixing trade with talk"
recs = json.load(sys.stdin)
with open(OUT, "a", encoding="utf-8") as f:
    for r in recs:
        r.setdefault("persona", PERSONA)
        assert r["category"] in CATS, r["category"]
        assert r["where"] in ("general", "brannoc")
        keys = ["persona","context","said","reply","debug","problem","category","should","where"]
        f.write(json.dumps({k: r[k] for k in keys}, ensure_ascii=False) + "\n")
print(len(recs), "appended")
