"""sum(N) heads — the counting semiring (N, +, *): engine vs. the naive reference evaluator
(Kleene iteration summing over all derivations), plus closed-form counts."""
import random
from math import comb

import pytest

from pdl import Engine
from pdl.reference import evaluate
from test_engine import DEVICES, check, incremental_check

COUNT_PROGRAMS = {
    "paths_left": """
        np(X, Y, sum(N)) :- e(X, Y), N = 1.
        np(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N = N1.""",
    "paths_right": """
        np(X, Y, sum(N)) :- e(X, Y), N = 1.
        np(X, Z, sum(N)) :- e(X, Y), np(Y, Z, N1), N = N1.""",
    "derivation_trees": """
        dt(X, Y, sum(N)) :- e(X, Y), N = 1.
        dt(X, Z, sum(N)) :- dt(X, Y, N1), dt(Y, Z, N2), N is N1 * N2.""",
    "weighted": """
        wp(X, Y, sum(W)) :- we(X, Y, W).
        wp(X, Z, sum(N)) :- wp(X, Y, N1), we(Y, Z, W), N is N1 * W.""",
    "single_source": """
        from0(Y, sum(N)) :- e(0, Y), N = 1.
        from0(Z, sum(N)) :- from0(Y, N1), e(Y, Z), N is 2 * N1.""",
    "group_sums": """
        outw(X, sum(W)) :- we(X, _, W).
        total(sum(W)) :- we(_, _, W).
        pairs(X, sum(N)) :- e(X, Y), e(Y, Z), N = 1.
        heavy(X) :- outw(X, W), W > 12.
        light(X) :- e(X, _), \\+ heavy(X).""",
    "even_odd": """
        odd(X, Y, sum(N)) :- e(X, Y), N = 1.
        odd(X, Z, sum(N)) :- even(X, Y, N1), e(Y, Z), N = N1.
        even(X, Z, sum(N)) :- odd(X, Y, N1), e(Y, Z), N = N1.""",
    "downstream": """
        np(X, Y, sum(N)) :- e(X, Y), N = 1.
        np(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N = N1.
        many(X, Y) :- np(X, Y, N), N > 2.
        unique(X, Y) :- np(X, Y, 1).
        node(X) :- e(X, _).
        none(X, Y) :- node(X), node(Y), X < Y, \\+ np(X, Y, _).""",
    "facts_and_mixed_values": """
        np(0, 1, 5).
        np(0, 1, 2).
        np(3, 4, 1).
        np(X, Y, sum(N)) :- e(X, Y), N = 1.
        np(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N = N1.
        lab(X, sum(V)) :- e(X, _), V = 1.
        lab(X, sum(V)) :- e(X, _), V = "x".""",
    "full_key_probe": """
        p(X, Y, sum(N)) :- e(X, Y), N = 1.
        p(X, Z, sum(N)) :- p(X, Y, N1), e(Y, Z), p(Y, Z, N2), N is N1 * N2.""",
    "nonlinear_mutual": """
        a(X, Y, sum(N)) :- e(X, Y), N = 1.
        a(X, Z, sum(N)) :- a(X, Y, N1), b(Y, Z, N2), N is N1 * N2.
        b(X, Y, sum(N)) :- e(X, Y), N = 2.
        b(X, Z, sum(N)) :- b(X, Y, N1), e(Y, Z), N = N1.""",
    "triple_product": """
        t(X, Y, sum(N)) :- e(X, Y), N = 1.
        t(X, W, sum(N)) :- t(X, Y, A), t(Y, Z, B), t(Z, W, C), N is A * B * C.""",
}


def dag_edb(rng, n=22, m=50, wmax=4, strings=False):
    node = (lambda i: f"v{i:02d}") if strings else (lambda i: i)
    e = set()
    while len(e) < m:
        a, b = rng.randrange(n), rng.randrange(n)
        if a < b:
            e.add((node(a), node(b)))
    return {"e": e, "we": {(a, b, (hash((a, b)) % wmax) + 1) for a, b in e}}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(COUNT_PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_counting_programs(name, seed, device):
    check(COUNT_PROGRAMS[name], dag_edb(random.Random(seed)), device)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["paths_left", "derivation_trees", "group_sums", "even_odd"])
def test_counting_with_string_nodes(name, device):
    check(COUNT_PROGRAMS[name], dag_edb(random.Random(4), strings=True), device)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["paths_left", "derivation_trees", "downstream"])
def test_counting_unpackable_keys(name, device):
    check(COUNT_PROGRAMS[name], dag_edb(random.Random(8)), device, max_pack_bits=8)


def grid(n):
    node = lambda i, j: i * n + j  # noqa: E731
    return node, {(node(i, j), node(i + di, j + dj)) for i in range(n) for j in range(n)
                  for di, dj in ((1, 0), (0, 1)) if i + di < n and j + dj < n}


@pytest.mark.parametrize("device", DEVICES)
def test_grid_path_counts_are_binomials(device):
    """Paths from the corner of an n×n grid: C(i+j, i). Counts (up to C(28,14) = 40M) exceed
    the key width of the node ids; `many` and `unique` read them downstream (a comparison,
    a constant), which works on wide columns without wider keys."""
    node, edges = grid(15)
    dev, kw = (device, {}) if device in ("cpu", "mps", "cuda") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    eng = Engine(COUNT_PROGRAMS["downstream"], device=dev, **kw)
    eng.add_facts("e", sorted(edges))
    eng.run()
    got = {(x, y): n for x, y, n in eng.tuples("np") if x == 0}
    assert got == {(0, node(i, j)): comb(i + j, i) for i in range(15) for j in range(15) if i + j}
    assert eng.tuples("many") == {(x, y) for x, y, n in eng.tuples("np") if n > 2}
    # counts are wide columns: they stay out of packed keys and do not widen them
    assert 2 ** eng.codec.B < comb(28, 14)


def test_cycles_are_reported():
    eng = Engine(COUNT_PROGRAMS["paths_left"], max_iterations=200)
    eng.add_facts("e", [(0, 1), (1, 2), (2, 0)])
    with pytest.raises(RuntimeError, match="infinite counts"):
        eng.run()


def test_int64_overflow_is_reported():
    """A chain of 70 diamonds has 2^70 paths."""
    edges = []
    for k in range(70):
        a, b, c, d = 3 * k, 3 * k + 1, 3 * k + 2, 3 * k + 3
        edges += [(a, b), (a, c), (b, d), (c, d)]
    eng = Engine("""from0(Y, sum(N)) :- e(0, Y), N = 1.
                    from0(Z, sum(N)) :- from0(Y, N1), e(Y, Z), N = N1.""")
    eng.add_facts("e", edges)
    with pytest.raises(OverflowError):
        eng.run()


@pytest.mark.parametrize("bad", [
    # a comparison on a recursive count is not a semiring operation
    "np(X, Y, sum(N)) :- e(X, Y), N = 1.\nnp(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N1 > 2, N = N1.",
    # adding to a recursive count is not linear
    "np(X, Y, sum(N)) :- e(X, Y), N = 1.\nnp(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N is N1 + 1.",
    # ignoring a recursive count
    "np(X, Y, sum(N)) :- e(X, Y), N = 1.\nnp(X, Z, sum(N)) :- np(X, Y, _), e(Y, Z), N = 1.",
    # a count used twice
    "np(X, Y, sum(N)) :- e(X, Y), N = 1.\nnp(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N is N1 * N1.",
    # recursion through a plain predicate
    "np(X, Y, sum(N)) :- e(X, Y), N = 1.\nr(X, Y) :- np(X, Y, _).\nnp(X, Z, sum(N)) :- r(X, Y), e(Y, Z), N = 1.",
])
def test_non_semiring_rules_are_rejected(bad):
    eng = Engine(bad)
    eng.add_facts("e", [(0, 1), (1, 2)])
    with pytest.raises(ValueError):
        eng.run()


def test_conflicting_declarations():
    with pytest.raises(ValueError, match="conflicting"):
        Engine("p(X, sum(N)) :- e(X, N).\np(X, min(N)) :- f(X, N).")


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["paths_left", "derivation_trees", "group_sums", "downstream"])
@pytest.mark.parametrize("seed", range(2))
def test_counting_incremental_updates(name, seed, device):
    rng = random.Random(seed)
    incremental_check(COUNT_PROGRAMS[name], dag_edb(rng), device, rng)


def test_reference_counts_derivations_not_heads():
    """Two derivations of the same head with equal values must both count."""
    src = "s(X, sum(N)) :- e(X, Y), N = 1.\nt(sum(W)) :- we(_, _, W)."
    ref = evaluate(src, {"e": {(0, 1), (0, 2)}, "we": {(0, 1, 3), (0, 2, 3)}})
    assert ref["s"] == {(0, 2)} and ref["t"] == {(6,)}


LINEAR = ["paths_left", "paths_right", "weighted", "single_source", "even_odd", "downstream",
          "facts_and_mixed_values"]
NONLINEAR = ["derivation_trees", "triple_product", "full_key_probe", "nonlinear_mutual"]


def _patched(settings, fn):
    import pdl.engine as E
    orig, seen = E.Engine.__init__, {}

    def patched(self, *a, **k):
        orig(self, *a, **k)
        for key, v in settings.items():
            setattr(self, key, v)
        seen["e"] = self

    E.Engine.__init__ = patched
    try:
        fn()
    finally:
        E.Engine.__init__ = orig
    return seen["e"]


def test_counting_runs_resident():
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    for name in LINEAR + NONLINEAR:
        eng = Engine(COUNT_PROGRAMS[name], device="mps", hybrid=False)   # (kept on the GPU)
        for p, rows in dag_edb(random.Random(0)).items():
            if p in eng.arity:
                eng.add_facts(p, sorted(rows))
        eng.run()
        assert eng.resident_strata >= 1, name


@pytest.mark.parametrize("name", LINEAR + NONLINEAR)
@pytest.mark.parametrize("seed", range(3))
def test_resident_counting_tiny_buffers(name, seed):
    """16-entry candidate buffers capped at 64 and 16-slot tables: overflows halt the batch,
    tables are rehashed, pieces shrink — and the counts must still be exact."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    edb = dag_edb(random.Random(seed), n=40, m=140)
    e = _patched({"resident_small_buffers": True, "resident_ccap_max": 64, "hybrid": False},
                 lambda: check(COUNT_PROGRAMS[name], edb, "mps"))
    assert e.resident_strata >= 1
    if name in ("paths_left", "paths_right", "weighted", "derivation_trees", "full_key_probe"):
        assert e.resident_info["rollbacks"] > 0 and e.resident_info["max_pieces"] > 1


def test_resident_counting_cycles_and_overflow():
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    eng = Engine(COUNT_PROGRAMS["paths_left"], device="mps", max_iterations=300)
    eng.add_facts("e", [(0, 1), (1, 2), (2, 0)])
    with pytest.raises(RuntimeError, match="infinite counts"):
        eng.run()
    edges = []
    for k in range(70):
        a, b, c, d = 3 * k, 3 * k + 1, 3 * k + 2, 3 * k + 3
        edges += [(a, b), (a, c), (b, d), (c, d)]
    eng = Engine(COUNT_PROGRAMS["single_source"].replace("2 * N1", "N1"), device="mps")
    eng.add_facts("e", edges)
    with pytest.raises(OverflowError):
        eng.run()


@pytest.mark.parametrize("resident", [True, False])
@pytest.mark.parametrize("name", LINEAR + NONLINEAR)
def test_counting_moves_from_cpu_to_gpu(name, resident):
    """Placed counting strata (hybrid): small inputs start on the CPU; when the deltas grow
    past 200 rows the stratum goes back to the GPU, where the host loop goes on - the counts
    stay exact. A stratum the GPU-resident counting loop takes runs there from the start."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    edb = dag_edb(random.Random(3), n=40, m=140)
    eng = _patched({}, lambda: check(COUNT_PROGRAMS[name], edb, "mps", hybrid_rows=(1, 200),
                                     resident=resident))
    assert eng.device == eng.main_device
    assert getattr(eng, "moves", 0) >= 2 or (resident and eng.resident_strata >= 1)


QUEENS_SETS = """
q(0, {}, {}, {}, sum(N)) :- start(_), N = 1.
q(R2, C2, A2, B2, sum(N)) :- q(R, C, A, B, N0), R < %(n)d, col(X), X notin C, Y is X + R, Y notin A,
    Z is X + %(n)d - R, Z notin B, R2 is R + 1, C2 is C \\/ {X}, A2 is A \\/ {Y}, B2 is B \\/ {Z}, N = N0.
answer(sum(N)) :- q(%(n)d, _, _, _, N0), N = N0.
"""
QUEENS = {5: 10, 6: 4, 7: 40, 8: 92}


def _queens(n, dev, **kw):
    e = Engine(QUEENS_SETS % {"n": n}, device=dev, **kw)
    e.add_facts("start", [(0,)])
    e.add_facts("col", [(i,) for i in range(n)])
    e.run()
    return e


@pytest.mark.parametrize("dev", ["cpu", "mps"])
def test_counting_rekeys_in_place(dev, monkeypatch):
    """Set values outgrow the key width in the middle of a counting stratum: the keys widen
    where they stand and the iteration is redone, instead of the whole run starting over."""
    if dev not in DEVICES:
        pytest.skip("needs MPS")
    import pdl.engine as E
    monkeypatch.setenv("PDL_RUSTLOOP", "0")   # (the tensor path's widening: on the CPU the Rust loop
    runs = []                                  # takes this recursion, and starts over to widen)
    orig = E.Engine._run
    monkeypatch.setattr(E.Engine, "_run", lambda self: runs.append(1) or orig(self))
    e = _queens(8, dev, resident=False)   # (the host loop: the resident one widens its own way)
    assert e.tuples("answer") == {(92,)}
    assert len(runs) == 1 and getattr(e, "rekeys", 0) >= 1


def test_gpu_sums_in_one_read(monkeypatch):
    """Counting strata on a GPU sum in one device read per iteration (_sum_reduce_g); group
    columns that outgrow their remembered widths (sets gaining elements) widen them; large
    inputs take the general path. The counts are the same every way."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    import pdl.engine as E
    calls = []
    orig = E.Engine._sum_reduce_g
    monkeypatch.setattr(E.Engine, "_sum_reduce_g", lambda self, *a, **k: calls.append(1) or orig(self, *a, **k))
    for n, want in QUEENS.items():
        assert _queens(n, "mps", hybrid=False).tuples("answer") == {(want,)}
    assert calls
    # no spare bits: every growth of a set column widens the widths again
    monkeypatch.setattr(E.Engine, "_spread", staticmethod(
        lambda tops: [max(1, int(t).bit_length()) for t in tops] if sum(
            max(1, int(t).bit_length()) for t in tops) <= 63 else None))
    assert _queens(7, "mps", hybrid=False).tuples("answer") == {(40,)}
    calls.clear()
    e = _patched({"small_rows": 0}, lambda: _queens(7, "mps", hybrid=False))
    assert e.tuples("answer") == {(40,)} and not calls


def test_resident_built_on_first_use(monkeypatch):
    """The GPU-resident loop is built when a stratum first asks for it: a run whose strata
    never do (no recursion here) does not pay for it."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    from pdl import resident
    built = []
    orig = resident.Resident.__init__
    monkeypatch.setattr(resident.Resident, "__init__", lambda self, e: built.append(1) or orig(self, e))
    e = Engine("c(X, sum(N)) :- e(X, _), N = 1.", device="mps")
    e.add_facts("e", [(1, 2), (1, 3), (2, 3)])
    e.run()
    assert e.tuples("c") == {(1, 2), (2, 1)} and not built
    assert e.resident_info["checkpoints"] == 0


RUST_LINEAR = {"paths_left", "paths_right", "weighted", "single_source", "even_odd", "downstream",
               "facts_and_mixed_values", "nonlinear_mutual"}   # (b below a: in a's stratum, one atom of it)


@pytest.mark.parametrize("name", sorted(COUNT_PROGRAMS))
def test_rust_loop_counts_as_tensors(name, monkeypatch):
    """A recursive sum in the Rust loop (linear: one atom of the stratum per rule - increments
    iterated as Engine._sum_fixpoint does) counts what the tensor path counts; a nonlinear one
    stays on the tensor path."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    rng = random.Random(len(name))
    edges = sorted({(i, j) for i in range(14) for j in range(i + 1, 14) if rng.random() < 0.3})
    weighted = [(x, y, rng.randint(1, 5)) for x, y in edges]

    def run(loop):
        monkeypatch.setenv("PDL_RUSTLOOP", loop)
        e = Engine(COUNT_PROGRAMS[name], device="cpu")
        e.add_facts("e", edges)
        e.add_facts("we", weighted)
        e.run()
        from pdl.parser import parse
        rec = {r.head.pred for r in parse(COUNT_PROGRAMS[name]).rules
               for l in r.body if getattr(l, "pred", None) == r.head.pred} | ({"odd", "even"} if name == "even_odd" else set())
        rust = {p for st in e.stats if st.why == "the Rust loop" for p in st.preds}
        return {p: e.tuples(p) for p in e.arity if not p.startswith("_")}, rec, rust
    got, rec, rust = run("1")
    want, _, _ = run("0")
    assert got == want
    if name in RUST_LINEAR:
        assert rec <= rust
    else:
        assert not (rec & {"dt", "p"}) & rust   # (two atoms of the stratum: the tensor path)


def test_rust_loop_cycles_and_float_sums(monkeypatch):
    """In the Rust loop: a cycle's infinite count is reported as on the tensor path; a damped
    walk's float sums converge to the same totals (increments below the tolerance not passed on)."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    monkeypatch.setenv("PDL_RUSTLOOP", "1")
    eng = Engine(COUNT_PROGRAMS["paths_left"], device="cpu", max_iterations=200)
    eng.add_facts("e", [(0, 1), (1, 2), (2, 0)])
    with pytest.raises(RuntimeError, match="infinite counts"):
        eng.run()
    walk = """
        pr(X, sum(P)) :- start(X), P = 1.0.
        pr(Y, sum(P)) :- pr(X, P1), w(X, Y, W), P is P1 * W."""
    w = [(1, 2, 0.4), (1, 3, 0.4), (2, 3, 0.2), (2, 1, 0.6), (3, 1, 0.9)]
    out = {}
    for loop in ("1", "0"):
        monkeypatch.setenv("PDL_RUSTLOOP", loop)
        e = Engine(walk, device="cpu")
        e.add_facts("start", [(1,)])
        e.add_facts("w", w)
        e.run()
        out[loop] = dict(e.tuples("pr"))
        assert (loop == "1") == any(st.why == "the Rust loop" and "pr" in st.preds for st in e.stats)
    assert out["1"].keys() == out["0"].keys() == {1, 2, 3}
    for k in out["1"]:
        assert out["1"][k] == pytest.approx(out["0"][k], rel=1e-5)
    assert out["1"][1] == pytest.approx(1 / (1 - 0.4 * 0.6 - 0.4 * 0.9 - 0.4 * 0.2 * 0.9), rel=1e-4)


def test_tuple_path_asked_takes_a_large_count_whole(monkeypatch):
    """PDL_PATH=tuple: a recursive sum over the Rust loop's row budget runs whole on the tuple
    path in Rust (as other strata do), not on tensors - the same counts."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    monkeypatch.setattr(Engine, "SMALL_FIRST_ROWS", 50)
    edges = [(l * 6 + i, (l + 1) * 6 + j) for l in range(6) for i in range(6) for j in range(6) if (i + j) % 2]
    out = {}
    for path in ("tuple", "tensor"):
        monkeypatch.setenv("PDL_PATH", path)
        e = Engine(COUNT_PROGRAMS["paths_right"], device="cpu")
        e.add_facts("e", edges)
        e.run()
        out[path] = e.tuples("np")
        assert (path == "tuple") == any(getattr(st, "path", "") == "tuple:rust" for st in e.stats)
    assert out["tuple"] == out["tensor"] and len(out["tuple"]) > 50
