"""Append break records to A_lore.jsonl. Reads a JSON array of records on stdin."""
import json
import sys
from pathlib import Path

OUT = Path(__file__).with_name("A_lore.jsonl")
CATS = {"misread", "wrong_subject", "missing_knowledge", "unknown_ok_but_bad",
        "contradiction", "grammar", "repetition", "tone", "followup", "secret", "other"}
KEYS = ["persona", "scene", "trust", "context", "said", "reply", "debug",
        "problem", "category", "should"]


def clean(v):
    if isinstance(v, str):
        return v.replace('"', "'")
    if isinstance(v, list):
        return [clean(x) for x in v]
    return v


recs = json.load(sys.stdin)
with OUT.open("a") as f:
    for r in recs:
        r.setdefault("persona", "lore")
        assert r["category"] in CATS, r["category"]
        r = {k: clean(r[k]) for k in KEYS}
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
n = sum(1 for _ in OUT.open())
print(f"appended {len(recs)}, total {n}")
