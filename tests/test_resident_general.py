"""General GPU-resident improvements: equations solved for a variable, keyless (cross-product)
join levels, rows too wide for one key (payload columns), counts kept out of keys, and
constrained (CLP) strata in the resident loop — with the reference evaluator / grounding oracle
as ground truth, and tiny buffers to force overflow, rollback, pieces and merges."""
import random

import pytest

from pdl import Engine, parse
from pdl.reference import evaluate
from test_engine import DEVICES, check
import test_clp as TC

MPS = "mps" in DEVICES


def _settings(settings, fn):
    import pdl.engine as E
    orig, seen = E.Engine.__init__, {}

    def patched(self, *a, **k):
        orig(self, *a, **k)
        for key, v in settings.items():
            setattr(self, key, v)
        seen["e"] = self

    E.Engine.__init__ = patched
    try:
        out = fn()
    finally:
        E.Engine.__init__ = orig
    return out if isinstance(out, E.Engine) else seen["e"]


EQUATIONS = """
    nxt(I, J) :- seq(I), I0 is I - 1, seq(I0), J is I0 + 2.
    back(I, K) :- seq(I), I is K + 3.
    chain(I, J) :- step(I, J).
    chain(I, K) :- chain(I, J), J0 is J + 1, step(J0, K0), K is K0 - 1.
    shift(A, B) :- pair(A, X), pair(B, Y), X - 1 #= Y + 1."""


def eq_edb(rng):
    return {"seq": {(i,) for i in range(0, 40) if rng.random() < 0.7},
            "step": {(a, a + rng.randrange(1, 4)) for a in range(30)},
            "pair": {(f"p{i}", rng.randrange(10)) for i in range(12)}}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("seed", range(3))
def test_equations_solved_for_a_variable(device, seed):
    """I0 = I - 1 with I0 known binds I = I0 + 1 (on every path), so joins get keys."""
    check(EQUATIONS, eq_edb(random.Random(seed)), device)


def test_parameter_table_and_wide_rows_run_resident():
    """A one-row parameter table (a keyless join level) and a 7-column relation (too wide for
    one key: payload columns) in a recursive stratum: GPU-resident, and exact."""
    if not MPS:
        pytest.skip("needs MPS")
    src = """
        reach(X) :- start(X).
        reach(Y) :- reach(X), wide(X, Y, A, B, C, D, E), lim(L), Y <= L, A + B + C + D + E >= 3."""
    rng = random.Random(1)
    edb = {"start": {(0,)}, "lim": {(80,)},
           "wide": {(a, rng.randrange(100), *[rng.randrange(1000) for _ in range(5)]) for a in range(100)}}
    e = _settings({}, lambda: check(src, edb, "mps"))
    assert e.resident_strata == len(e.stats), (e.resident_strata, len(e.stats))


@pytest.mark.parametrize("name", ["one_clock", "two_clocks", "intervals", "orders", "facts_and_constants"])
@pytest.mark.parametrize("seed", range(2))
def test_constrained_strata_resident_dbm(name, seed):
    if not MPS:
        pytest.skip("needs MPS")
    e = TC.ccheck(TC.CLP_PROGRAMS[name], TC.clp_edb(random.Random(seed)), "mps")
    assert e.resident_strata >= 1


@pytest.mark.parametrize("name", ["budgets"])  # the others have no key column: host loop
def test_constrained_strata_resident_octagons(name):
    if not MPS:
        pytest.skip("needs MPS")
    edb = TC.clp_edb(random.Random(0))
    edb["budget"] = {(f"p{i}", random.Random(i).randrange(2, 9)) for i in range(3)}
    e = TC.ccheck(TC.OCT_PROGRAMS[name], edb, "mps", domain="oct")
    assert e.resident_strata >= 1


@pytest.mark.parametrize("name", ["coloring", "neq_join"])
def test_constrained_strata_resident_finite_domains(name):
    if not MPS:
        pytest.skip("needs MPS")
    e = TC.ccheck(TC.FD_PROGRAMS[name], TC.fd_edb(random.Random(0)), "mps", n=TC.N_FD, domain="fd",
                  fd_size=TC.N_FD + 1)
    assert e.resident_strata >= 1


@pytest.mark.parametrize("settings", [{"resident_small_buffers": True, "resident_ccap_max": 64},
                                      {"resident_head_max": 32},
                                      {"resident_head_max": 32, "resident_small_buffers": True}])
@pytest.mark.parametrize("name", ["one_clock", "two_clocks", "intervals"])
@pytest.mark.parametrize("seed", range(2))
def test_resident_constraints_under_overflow(settings, name, seed):
    """Tiny candidate buffers and heads: overflow → rollback → grow, pieces, synchronous pieces
    with merges of payload-carrying heads — and the zones must still equal the oracle's."""
    if not MPS:
        pytest.skip("needs MPS")
    edb = TC.clp_edb(random.Random(seed))
    e = _settings(settings, lambda: TC.ccheck(TC.CLP_PROGRAMS[name], edb, "mps"))
    assert e.resident_strata >= 1


def test_coloring_example_matches_dp():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "python" / "coloring"))
    import coloring as C
    for n, p, seed in [(300, 0.15, 1), (300, 0.25, 2), (600, 0.12, 3)]:
        edges, facts = C.instance(n, 4, p, seed)
        for dev in ["cpu"] + (["mps"] if MPS else []):
            eng = Engine(C.program(4), device=dev, domain="fd", fd_size=3)
            for q, rows in facts.items():
                eng.add_facts(q, rows)
            eng.run()
            assert bool(eng.tuples("colourable")) == C.python_dp(n, 4, edges), (n, dev)
            if dev == "mps":
                assert eng.resident_strata == len(eng.stats)


def test_knapsack_example_matches_dp():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "python" / "knapsack"))
    import knapsack as K
    items, facts = K.instance(60, 800, seed=3)
    best, ways = K.numpy_dp(items, 800)
    for dev in ["cpu"] + (["mps"] if MPS else []):
        for src, out, want in [(K.KNAPSACK, "opt", best), (K.COUNT, "exact", ways)]:
            eng = Engine(src, device=dev)
            for p, rows in facts.items():
                eng.add_facts(p, rows)
            eng.run()
            assert next(iter(eng.tuples(out)))[0] == want, (dev, out)


def _many_joins(distinct: bool, k: int = 6):
    """A recursive constrained rule joining k weight atoms: of one relation `w` (sharing its
    buffers) or of k different relations w0..w(k-1) (too many distinct buffers for a kernel)."""
    ws = [f"w{j}" if distinct else "w" for j in range(k)]
    body = ", ".join(f"{w}({'A' if j % 2 else 'B'}, W{j})" for j, w in enumerate(ws))
    src = f"""
        p(A ; X) :- start(A), X >= 0, X <= 3.
        p(B ; Y) :- p(A ; X), e(A, B), {body}, {' + '.join(f'W{j}' for j in range(k))} >= 2, Y is X + 1.
        q(A) :- p(A ; _).
        r(A, B) :- e(A, B), {body}."""
    rng = random.Random(4)
    facts = {"start": [(0,)], "e": sorted({(a, rng.randrange(30)) for a in range(30) for _ in range(2)})}
    for w in set(ws):
        facts[w] = [(a, rng.randrange(1, 3)) for a in range(30)]
    return src, facts


def _run_both(src, facts):
    out = []
    for res in [True, False]:
        e = Engine(src, device="mps", resident=res, clp_bound=10)
        for p, rows in facts.items():
            e.add_facts(p, rows)
        e.run()
        out.append(e)
    return out


@pytest.mark.parametrize("k", [5, 6, 8])
def test_many_joins_run_resident(k):
    """More than 4 joins per rule: a GPU-resident kernel binds each distinct buffer once, so
    repeated atoms of one relation fit (Fischer's delay rule joins `inv` once per process)."""
    if not MPS:
        pytest.skip("needs MPS")
    res, host = _run_both(*_many_joins(False, k))
    assert res.resident_strata == len(res.stats)
    for p in ["q", "r"]:
        assert res.tuples(p) == host.tuples(p) and len(res.tuples(p)) > 1, p
    assert res.solutions("p", 0, 12) == host.solutions("p", 0, 12)


def test_declined_constrained_stratum_leaves_no_stale_copy():
    """A constrained stratum the GPU-resident loop declines (here: more distinct buffers than a
    kernel can bind) runs on the host; a later resident stratum reading it must see all its rows,
    not the copy loaded while deciding (Fischer with 6 processes once saw only the initial state)."""
    if not MPS:
        pytest.skip("needs MPS")
    res, host = _run_both(*_many_joins(True, 8))
    assert res.resident_strata < len(res.stats)  # (the stratum of p is declined)
    assert len(res.tuples("q")) > 1 and res.tuples("q") == host.tuples("q")


@pytest.fixture
def always_fused():
    """Fused loops for every small iteration (normally only from FUSED_MIN candidates on)."""
    import pdl.resident as R
    old = R.FUSED_MIN
    R.FUSED_MIN = 0
    yield
    R.FUSED_MIN = old


@pytest.mark.parametrize("settings", [{}, {"resident_small_buffers": True, "resident_ccap_max": 64},
                                      {"resident_head_max": 64}])
@pytest.mark.parametrize("name", ["0/1 knapsack", "TSP", "set cover", "max independent set (bandwidth w)",
                                  "3-colouring (bandwidth w)", "weighted late jobs", "#exact cover", "SAT (bandwidth w)"])
def test_fused_loops_match_python(name, settings, always_fused):
    """Many iterations in one launch (one threadgroup, barriers between the phases): the same
    answers, also with tiny buffers (the loop must stop before any of them overflows)."""
    if not MPS:
        pytest.skip("needs MPS")
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
    import np_problems as NP
    prob = NP.PROBLEMS[name]
    for seed in range(2):
        facts, data = prob["instance"](prob["sizes"]["test"], seed)
        want = prob["baseline"](data)

        def run():
            eng = Engine(NP.program_of(name, prob["sizes"]["test"]), device="mps", **prob.get("engine", {}))
            for p, rows in facts.items():
                eng.add_facts(p, rows)
            eng.run()
            return eng
        eng = _settings(settings, run)
        assert prob["answer"](eng) == want
        if not settings and name == "0/1 knapsack":  # (counting strata have their own loop)
            assert eng.resident_info["fused_launches"] > 0


@pytest.mark.parametrize("name", ["one_clock", "two_clocks", "intervals"])
def test_fused_loops_constrained(name, always_fused):
    if not MPS:
        pytest.skip("needs MPS")
    e = TC.ccheck(TC.CLP_PROGRAMS[name], TC.clp_edb(random.Random(0)), "mps")
    assert e.resident_strata >= 1


def test_overflowed_batches_do_not_widen():
    """A batch that overflows its head reads rows past the capacity before the host rolls it
    back; a widen report from it must not restart the run (with per-column widths such
    garbage easily exceeds a narrow column)."""
    if not MPS:
        pytest.skip("needs MPS")
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
    import np_problems as NP
    prob = NP.PROBLEMS["SAT (bandwidth w)"]
    size = (300, 12, 1.0)
    facts, data = prob["instance"](size, 1)

    def run():
        eng = Engine(NP.program_of("SAT (bandwidth w)", size), device="mps")
        for p, rows in facts.items():
            eng.add_facts(p, rows)
        eng.run()
        return eng
    eng = _settings({"resident_small_buffers": True}, run)
    assert prob["answer"](eng) == prob["baseline"](data)
    assert eng.resident_info["rollbacks"] > 0 and not getattr(eng, "_col_min_bits", None)
