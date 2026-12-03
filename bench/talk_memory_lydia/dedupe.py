"""The old path of bench/talk_mem_dedupe.py lydia [--write]."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import talk_mem_dedupe  # noqa: E402

talk_mem_dedupe.main("lydia", "--write" in sys.argv)
