"""Replays the breaks of a Lydia stress round (bench/talk_stress_lydia/ROUND/*.jsonl): each in a fresh
talk, in its scene and at its trust, the player's earlier lines first, then the line that broke - and
writes what Lydia says now beside what Lydia said then and what Lydia should have said.

    python bench/talk_stress_lydia/replay.py round1 > out.jsonl

(The old path: it is bench/talk_replay.py round1 --char lydia --json.)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import talk_replay  # noqa: E402

sys.argv = [sys.argv[0], *sys.argv[1:], "--char", "lydia", "--json"]
talk_replay.main()
