"""Every problem of bench/np_problems.py on small instances, on every evaluation path, against
its standard Python solution."""
import sys
from pathlib import Path

import pytest

from pdl import Engine
from test_engine import DEVICES

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import np_problems as NP  # noqa: E402


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(NP.PROBLEMS))
@pytest.mark.parametrize("seed", range(3))
def test_problem(name, seed, device):
    prob = NP.PROBLEMS[name]
    size = prob["sizes"]["test"]
    facts, data = prob["instance"](size, seed)
    want = prob["baseline"](data)
    dev, kw = (device, {}) if device in ("cpu", "mps") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    eng = Engine(NP.program_of(name, size), device=dev, **NP.engine_of(name, size), **kw)
    for p, rows in facts.items():
        eng.add_facts(p, rows)
    eng.run()
    assert prob["answer"](eng) == want


@pytest.mark.parametrize("seed", range(4))
def test_numpy_baselines_agree(seed):
    """The vectorized baselines of the table problems against the textbook ones."""
    for size in [(40, 4, 0.5), (60, 6, 0.4)]:
        _, data = NP.mis_instance(size, seed)
        assert NP.mis_numpy(data) == NP.mis_baseline(data)
        assert NP.maxcut_numpy(data) == NP.maxcut_baseline(data)
    _, data = NP.subset_sum_instance((12, 30), seed)
    assert NP.count_subsets_numpy(data) == NP.count_subsets_baseline(data)
