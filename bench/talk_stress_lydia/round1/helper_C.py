"""Append break records (JSON lines) to C_fight.jsonl.
Usage: python helper_C.py records.json   (a JSON list of dicts)"""
import json, sys, os
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "C_fight.jsonl")
recs = json.load(open(sys.argv[1]))
keys = ["persona","scene","trust","context","said","reply","debug","problem","category","should"]
with open(out, "a") as f:
    for r in recs:
        r.setdefault("persona", "fight")
        r.setdefault("trust", None)
        f.write(json.dumps({k: r.get(k) for k in keys}, ensure_ascii=False) + "\n")
print(len(recs), "appended to", out)
