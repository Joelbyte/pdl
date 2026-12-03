#!/usr/bin/env python3
"""Append break records to B_personal.jsonl.

Usage: helper_B.py breaks.json   (a JSON list of break dicts, persona filled in)
"""
import json, sys, os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "B_personal.jsonl")
PERSONA = "warm chatty player getting to know Brannoc as a person"
CATS = {"misread", "wrong_subject", "missing_knowledge", "unknown_ok_but_bad",
        "contradiction", "grammar", "repetition", "tone", "trade", "followup", "other"}
KEYS = ["persona", "context", "said", "reply", "debug", "problem", "category", "should", "where"]

def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        items = json.load(f)
    with open(OUT, "a", encoding="utf-8") as out:
        for it in items:
            it.setdefault("persona", PERSONA)
            assert it["category"] in CATS, it["category"]
            assert it["where"] in ("general", "brannoc"), it["where"]
            rec = {k: it[k] for k in KEYS}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    n = sum(1 for _ in open(OUT, encoding="utf-8"))
    print(f"appended {len(items)}; total {n}")

if __name__ == "__main__":
    main()
