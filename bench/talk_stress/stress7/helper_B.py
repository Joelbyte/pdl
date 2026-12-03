#!/usr/bin/env python3
"""Append break records to B_personal.jsonl. Usage: helper_B.py < records.json (a JSON list or one object)."""
import json, sys, os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "B_personal.jsonl")
CATS = {"misread","wrong_subject","missing_knowledge","unknown_ok_but_bad","contradiction","grammar","repetition","tone","trade","followup","other"}
data = json.load(sys.stdin)
if isinstance(data, dict): data = [data]
with open(OUT, "a", encoding="utf-8") as f:
    for r in data:
        r.setdefault("persona", "B_personal: warm chatty player getting to know Brannoc")
        assert r["category"] in CATS, r["category"]
        assert r["where"] in ("general", "brannoc")
        rec = {k: r[k] for k in ["persona","context","said","reply","debug","problem","category","should","where"]}
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
print(sum(1 for _ in open(OUT, encoding="utf-8")), "records")
