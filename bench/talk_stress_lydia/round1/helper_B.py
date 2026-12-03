"""Append break records to B_personal.jsonl. Usage: helper_B.py < records.py-literal-list (JSON list on stdin)."""
import json, sys, os
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "B_personal.jsonl")
recs = json.load(sys.stdin)
keys = ["persona","scene","trust","context","said","reply","debug","problem","category","should"]
with open(out, "a", encoding="utf-8") as f:
    for r in recs:
        r.setdefault("persona", "personal")
        f.write(json.dumps({k: r[k] for k in keys}, ensure_ascii=False) + "\n")
print("appended", len(recs), "->", sum(1 for _ in open(out)))
