"""A language model as external predicates (llm/neurosym/llm_external.py), parked with the
model: Brannoc with a small model, and with one that fails to load (the rules answer)."""
import os
import sys
from pathlib import Path

import pytest

from pdl.engine import Engine
from pdl.parser import String
from pdl.program import read

ROOT = Path(__file__).resolve().parents[2]   # (gpu_datalog: this is llm/tests/)


MODEL = Path(os.environ.get("PDL_TEST_MODEL", "~/.cache/pdl-models/SmolLM2-135M-Instruct")).expanduser()


def llm_module():
    """llm/neurosym/llm_external.py as a program loaded it (once per process)."""
    return next(m for k, m in sys.modules.items() if k.startswith("pdl_external_") and hasattr(m, "answers"))


@pytest.mark.skipif(not (MODEL / "model.safetensors").exists(), reason="no SmolLM2 model downloaded")
def test_brannoc_with_a_language_model(monkeypatch):
    """The model ranks only the moves the rules allow; its words are vetted."""
    src = read((ROOT / "llm" / "neurosym" / "brannoc.lp").read_text(), base=str(ROOT / "llm" / "neurosym"))
    monkeypatch.setenv("PDL_LLM", "on")
    monkeypatch.setenv("PDL_LLM_ADAPTER", "off")
    monkeypatch.setattr(llm_module(), "DIR", MODEL)
    e = Engine(src.text, device="cpu")
    e.set_facts("purse", [(8,)])
    e.set_facts("heard", [(String("Give me that sword, I want to fight the warden!"),)])
    e.run()
    may = {m for (m,) in e.tuples("may")}
    assert "sell(sword)" not in {str(m) for m in may}
    (m,), = e.tuples("does")
    assert m in may
    assert abs(sum(p for _, p in e.tuples("belief")) - 1.0) < 1e-4
    (said,), = e.tuples("says")
    assert isinstance(said, String) and said.text


def test_a_model_that_fails_to_load_leaves_the_rules(monkeypatch, tmp_path, capfd):
    """Brannoc with a language model whose files are broken: the load fails, it is said once, and
    the rules answer every line by themselves (as with no model at all)."""
    talk = ROOT / "llm" / "talk"
    src = read((talk / "brannoc_llm.lp").read_text(), base=str(talk))
    broken = tmp_path / "Broken-Model"
    broken.mkdir()
    (broken / "config.json").write_text("{}")
    (broken / "model.safetensors").write_bytes(b"not a model")
    monkeypatch.setenv("PDL_LLM", "on")
    monkeypatch.setenv("PDL_LLM_BACKEND", "torch")
    monkeypatch.setenv("PDL_LLM_DEVICE", "cpu")
    monkeypatch.setattr(llm_module(), "DIR", broken)
    e = Engine(src.text, device="cpu")
    for line in ("How much is a potion?", "Tell me about the warden."):
        e.set_facts("heard", [(String(line),)])
        e.set_facts("pc", [("knight", 12, 12, 50, 1)])
        e.run()
        assert e.tuples("reply") and not e.tuples("llm_move")   # (the rules' own reply)
    err = capfd.readouterr().err
    assert err.count("loading Broken-Model failed") == 1
