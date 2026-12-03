"""The tactical player with some of the heroes' own moves left unused, named in the environment:
TACTICAL_OFF=block,bash (an ablation of single moves)."""

import os

from sim_bots import tactical


def act(a, cls, mem):
    mem.setdefault("off", set(filter(None, os.environ.get("TACTICAL_OFF", "").split(","))))
    return tactical.act(a, cls, mem)
