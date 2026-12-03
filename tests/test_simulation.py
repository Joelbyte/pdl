"""examples/simulation: worlds run tick by tick (Fire, Life, the flow field). Every query written in
a file (% ?- goal.) still gives the answer written under it; their pages are tested with the
other views (tests/test_view.py: Life; tests/test_games.py: Fire's session)."""
from pathlib import Path

import pytest
import torch

from example_dirs import mains
from test_tour import answers_of, queries

SIM = Path(__file__).resolve().parents[1] / "examples" / "simulation"
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
FILES = [f for f in mains(SIM)                       # (queries with their answers written under them;
         if queries(SIM / f) and all(want for _, _, want in queries(SIM / f))]   # fire.lp's are prompts to try)


def test_the_simulations_are_here():
    assert {f.split("/")[0] for f in mains(SIM)} >= {"fire", "life", "flow_field"}


@pytest.mark.parametrize("name", FILES)
def test_simulation(name):
    path = SIM / name
    qs = queries(path)
    got = answers_of(path, [g for _, g, _ in qs], DEVICE)
    for (i, goal, want), ans in zip(qs, got):
        assert ans == want, f"{name}:{i + 1}: ?- {goal}"
