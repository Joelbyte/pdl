"""Append break records (one JSON object per stdin line) to D_chaos.jsonl, validated."""
import json, sys, pathlib
OUT = pathlib.Path(__file__).with_name("D_chaos.jsonl")
CATS = {"misread","wrong_subject","missing_knowledge","unknown_ok_but_bad","contradiction",
        "grammar","repetition","tone","followup","secret","trade","other"}
KEYS = ["persona","scene","trust","context","said","reply","debug","problem","category","should"]
n = 0
with OUT.open("a") as f:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        r.setdefault("persona", "chaos")
        missing = [k for k in KEYS if k not in r]
        assert not missing, (missing, r)
        assert r["category"] in CATS, r["category"]
        f.write(json.dumps({k: r[k] for k in KEYS}, ensure_ascii=False) + "\n")
        n += 1
print("appended", n, "total", sum(1 for _ in OUT.open()))
