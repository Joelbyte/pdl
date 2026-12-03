"""examples/gpu/smollm/smollm.lp: SmolLM2-135M-Instruct in Datalog. Its pieces are Hugging Face's
tokenizer's and its logits its Llama's (smollm.py's references) - if the model is downloaded
(SMOLLM_DIR, else ~/.cache/pdl-models/SmolLM2-135M-Instruct; skipped without it)."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIR = Path(os.environ.get("SMOLLM_DIR", "~/.cache/pdl-models/SmolLM2-135M-Instruct")).expanduser()


@pytest.fixture(scope="module")
def model():
    if not (DIR / "model.safetensors").exists():
        pytest.skip(f"no model in {DIR}")
    sys.path.insert(0, str(ROOT / "examples" / "gpu" / "smollm"))
    import smollm
    m = smollm.load(DIR)
    return smollm, m


def test_pieces_and_logits_are_the_references(model):
    smollm, m = model
    assert smollm.check(m, smollm.engine(m))


def test_a_reply_goes_on_from_the_cache(model):
    """Two pieces a run at a time, the cache carried: the same as the whole sequence at once."""
    smollm, m = model
    import numpy as np
    e = smollm.engine(m)
    smollm.give(e, smollm.template([("user", "Say hello.")]))
    toks = []
    for _ in range(3):
        t, _ = smollm.step(e)
        toks.append(t)
    e.run()   # (the carried sequence: read after the run that takes it in)
    seq = [t for _, t in sorted(e.tuples("seq"))]
    assert seq[-3:] == toks
    want = smollm.ref_logits(m, seq)
    got = np.full_like(want, -np.inf)
    for t, s in e.tuples("logit"):
        got[t] = s
    assert np.abs(got - want).max() < 1e-3 * np.abs(want).max()
