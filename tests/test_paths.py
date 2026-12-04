"""Which path evaluates a stratum (pdl/paths.py): the hints (%! path, %! realtime), PDL_PATH,
and the cost model. Every path asked must give the model auto gives; the stats say which ran."""
import pytest

from pdl import Engine
from pdl.paths import Costs, Policy, scan

SRC = """
e(1, 2). e(2, 3). e(3, 4). e(4, 2). e(5, 6).
w(1, 2, 5). w(2, 3, 1). w(1, 3, 9).
reach(X, Y) :- e(X, Y).
reach(X, Z) :- reach(X, Y), e(Y, Z).
cyc(X) :- reach(X, X).
best(X, Y, min(C)) :- w(X, Y, C).
best(X, Z, min(C)) :- best(X, Y, A), w(Y, Z, B), C is A + B.
far(X) :- e(X, _), \\+ cyc(X), X > 1.
"""


def model(src, monkeypatch, env=None, runs=3):
    monkeypatch.delenv("PDL_PATH", raising=False)
    if env:
        monkeypatch.setenv("PDL_PATH", env)
    e = Engine(src, device="cpu")
    e.ran = {}   # (stratum -> (path, why), as last evaluated - not taken from the cache)
    for k in range(runs):   # (runs again with a fact changed: the cost model's later choices too)
        e.set_facts("e", [(1, 2), (2, 3), (3, 4), (4, 2), (5, 6)][: 5 - k])
        e.run()
        e.ran.update({",".join(sorted(st.preds)): (st.path, st.why) for st in e.stats if st.path != "cache"})
    return {p: sorted(map(repr, e.tuples(p))) for p in e.rels if not p.startswith("_")}, e


def paths(e):
    return e.ran


def test_scan():
    assert scan("%! path tuple\n%! path tensor reach/2, cyc\n%! realtime\n") == \
        (("path", "tuple", ()), ("path", "tensor", ("reach/2", "cyc")), ("realtime",))
    assert scan("a(1).\n% not a hint: %! path gpu\n") == ()
    with pytest.raises(ValueError, match="no such path"):
        scan("%! path fast\n")


def test_policy(monkeypatch):
    monkeypatch.delenv("PDL_PATH", raising=False)
    pol = Policy()
    pol.add(scan("%! path tensor reach/2\n%! path gpu cyc\n%! realtime\n"))
    ar = {"reach": 2, "cyc": 1, "far": 1, "p/2": 2}
    assert pol.of(["reach"], ar) == ("tensor", "%! path tensor reach/2")
    assert pol.of(["cyc"], ar)[0] == "gpu"
    assert pol.of(["far"], ar) == ("tuple", "%! realtime")
    pol2 = Policy()
    pol2.add(scan("%! path tuple p/2\n"))
    assert pol2.of(["p/2"], ar)[0] == "tuple" and pol2.of(["far"], ar)[0] == "auto"
    monkeypatch.setenv("PDL_PATH", "tensor")
    pol3 = Policy()   # (PDL_PATH: read as the engine is made)
    pol3.add(scan("%! realtime\n"))
    assert pol3.of(["far"], ar) == ("tensor", "PDL_PATH")


@pytest.mark.parametrize("hint", ["%! path tuple", "%! path tensor", "%! path gpu", "%! realtime",
                                  "%! path tensor reach/2\n%! path tuple cyc, far"])
def test_hints_same_model(hint, monkeypatch):
    auto, _ = model(SRC, monkeypatch)
    got, e = model(hint + "\n" + SRC, monkeypatch)
    assert got == auto
    ran = paths(e)
    if hint in ("%! path tuple", "%! realtime"):
        assert ran["reach"][0].startswith("tuple") and ran["far"][0].startswith("tuple")
        from pdl import core
        if core.available():   # (a min head: Rust keeps the best per group)
            assert ran["best"][0] == "tuple:rust"
        else:                  # (Python's small path does not)
            assert ran["best"][0] == "tensor" and "cannot" in ran["best"][1]
    elif "reach/2" in hint:
        assert ran["reach"][0] == "tensor" and ran["far"][0].startswith("tuple")
    else:
        assert not any(p.startswith("tuple") for p, _ in ran.values())


@pytest.mark.parametrize("env", ["tuple", "tensor", "auto"])
def test_env(env, monkeypatch):
    auto, _ = model(SRC, monkeypatch)
    got, e = model(SRC, monkeypatch, env)
    assert got == auto
    if env == "tensor":
        assert e.small_first_strata == 0 and e.core_strata == 0


def test_hints_kept_through_arities(monkeypatch):
    """A name with two arities is two predicates (p/1, p/2): a hint names one of them."""
    monkeypatch.delenv("PDL_PATH", raising=False)
    e = Engine("%! path tensor p/2\nq(1). q(2).\np(X) :- q(X).\np(X, Y) :- q(X), q(Y).\n", device="cpu")
    e.run()
    ran = {",".join(sorted(st.preds)): (st.path, st.why) for st in e.stats}
    assert ran["p/2"][0] == "tensor" and ran["p/2"][1] == "%! path tensor p/2"
    assert ran["p/1"][1] != "%! path tensor p/2"


def test_costs():
    # (unmeasured: the priors - a one-rule stratum copying 100 rows: a tuple at a time; 20
    # rules over 2 million rows in Python: tensors)
    assert Costs().choose("rust", 1, 100, 100)[0] == "tuple"
    assert Costs().choose("python", 20, 2_000_000, 2_000_000)[0] == "tensor"
    # (a first run is cold: measured again; then the other path tried; then the cheaper)
    c = Costs()
    c.note("tuple", 0.0004, 100)
    assert c.choose("rust", 1, 100, 100)[0] == "tuple"   # (cold, and close to tensors' prior)
    c.note("tuple", 0.002, 100)
    assert c.seen["tuple"][0] == 0.002   # (the cold run replaced)
    assert c.choose("rust", 1, 100, 100)[0] == "tensor"
    c.note("tensor", 0.001, 100)
    c.note("tensor", 0.001, 100)
    assert c.choose("rust", 1, 100, 100)[0] == "tensor"
    for _ in range(20):   # (tensors grew slower: the estimate follows, a quarter a run at most)
        c.note("tensor", 0.050, 100)
    assert c.choose("rust", 1, 100, 100)[0] == "tuple"
