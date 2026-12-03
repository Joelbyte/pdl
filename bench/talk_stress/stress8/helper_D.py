"""Append break records (JSON lines) to D_chaos.jsonl.

Usage: python helper_D.py breaks.json   (file holds a JSON list of break dicts)
       python helper_D.py --stats
"""
import json
import sys
from collections import Counter
from pathlib import Path

OUT = Path(__file__).with_name("D_chaos.jsonl")
KEYS = ["persona", "context", "said", "reply", "debug", "problem",
        "category", "should", "where"]
CATS = {"misread", "wrong_subject", "missing_knowledge", "unknown_ok_but_bad",
        "contradiction", "grammar", "repetition", "tone", "trade",
        "followup", "other"}


def main():
    if sys.argv[1] == "--stats":
        rows = [json.loads(l) for l in OUT.read_text().splitlines() if l.strip()]
        print(len(rows), Counter(r["category"] for r in rows))
        return
    items = json.loads(Path(sys.argv[1]).read_text())
    with OUT.open("a") as f:
        for it in items:
            assert it["category"] in CATS, it["category"]
            assert it["where"] in ("general", "brannoc")
            f.write(json.dumps({k: it[k] for k in KEYS}, ensure_ascii=False) + "\n")
    print("appended", len(items))


if __name__ == "__main__":
    main()
