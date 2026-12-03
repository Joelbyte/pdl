"""The tactical player with none of the heroes' own moves (block, bash, zap, leap, whirl): an
ablation, to see what the moves are worth under the new rules."""

from sim_bots import tactical


def act(a, cls, mem):
    mem.setdefault("off", {"block", "bash", "zap", "leap", "whirl"})
    return tactical.act(a, cls, mem)
