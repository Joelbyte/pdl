"""The old path of bench/talk_mem_scene.py lydia: writes examples/games/vaults/lydia_mem_scene.lp."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import talk_mem_scene  # noqa: E402

talk_mem_scene.main("lydia")
