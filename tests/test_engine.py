"""Engine vs. naive reference, on CPU and (if available) Apple MPS.

Run:  python -m pytest -q tests
"""
import random

import pytest
import torch

from pdl import Engine, parse
from pdl.reference import evaluate

# "mps": GPU-resident fixpoint loop (default on MPS); "mps-host": whole-rule kernels driven by
# the host loop; "mps-unfused": the plain tensor path (both kept on the GPU: hybrid=False).
DEVICES = ["cpu"] + (["mps", "mps-host", "mps-unfused"] if torch.backends.mps.is_available() else []) + \
          (["cuda"] if torch.cuda.is_available() else [])

PROGRAMS = {
    "tc_linear": """
        path(X, Y) :- edge(X, Y).
        path(X, Z) :- path(X, Y), edge(Y, Z).""",
    "tc_doubling": """
        path(X, Y) :- edge(X, Y).
        path(X, Z) :- path(X, Y), path(Y, Z).""",
    "same_generation": """
        sg(X, Y) :- par(X, P), par(Y, P), X != Y.
        sg(X, Y) :- par(X, A), sg(A, B), par(Y, B).""",
    "points_to": """
        pts(V, O)       :- alloc(V, O).
        pts(V, O)       :- assign(V, U), pts(U, O).
        hpts(O1, F, O2) :- store(U, F, V), pts(U, O1), pts(V, O2).
        pts(V, O2)      :- load(V, U, F), pts(U, O1), hpts(O1, F, O2).""",
    "negation_consts_repeats": """
        node(X) :- edge(X, _).
        node(Y) :- edge(_, Y).
        path(X, Y) :- edge(X, Y).
        path(X, Z) :- path(X, Y), edge(Y, Z).
        from0(Y) :- path(0, Y).
        unreach(X) :- node(X), \\+ from0(X), X != 0.
        cyc(X) :- path(X, X).
        selfloop(X) :- edge(X, X).
        acyclic_edge(X, Y) :- edge(X, Y), \\+ path(Y, X).
        nosucc(X) :- node(X), \\+ edge(X, _).""",
    "triangles_cmp": """
        tri(A, B, C) :- edge(A, B), edge(B, C), edge(A, C), A < B, B < C.
        big(X, Y) :- edge(X, Y), X >= 5, Y <= 20.""",
    "deep_bodies": """
        node(X) :- edge(X, _).
        p3(A, D) :- edge(A, B), edge(B, C), edge(C, D), \\+ edge(A, D), A < D.
        p4(A, E) :- edge(A, B), edge(B, C), edge(C, D), edge(D, E), B != D, \\+ selfl(C).
        selfl(X) :- edge(X, X).
        reach2(X, Z) :- edge(X, Y), edge(Y, Z), node(Z), Z != X.
        reach2(X, Z) :- reach2(X, Y), edge(Y, W), edge(W, Z), \\+ selfl(W).""",
    "mutual_recursion": """
        even(X, X) :- edge(X, _).
        odd(X, Z) :- even(X, Y), edge(Y, Z).
        even(X, Z) :- odd(X, Y), edge(Y, Z).""",
    "cross_product_and_assign": """
        a(X) :- edge(X, _), X < 4.
        b(Y) :- edge(_, Y), Y > 25.
        pair(X, Y) :- a(X), b(Y).
        copy(X, Y, Z) :- pair(X, Y), Z = X.
        lab(X, "small") :- a(X).
        quad(A, B, C, D) :- edge(A, B), edge(B, C), edge(C, D), A < D.""",
}


def random_edb(rng, n=30, m=70):
    edge = {(rng.randrange(n), rng.randrange(n)) for _ in range(m)}
    par = {(i, rng.randrange(i)) for i in range(1, n)}
    alloc = {(rng.randrange(n), rng.randrange(n // 3)) for _ in range(n // 2)}
    assign = {(rng.randrange(n), rng.randrange(n)) for _ in range(n)}
    load = {(rng.randrange(n), rng.randrange(n), rng.randrange(3)) for _ in range(n // 2)}
    store = {(rng.randrange(n), rng.randrange(3), rng.randrange(n)) for _ in range(n // 2)}
    return dict(edge=edge, par=par, alloc=alloc, assign=assign, load=load, store=store)


def check(src, edb, device, expect_fused=False, **kw):
    prog = parse(src)
    preds = {r.head.pred for r in prog.rules}
    used = {l.pred if hasattr(l, "pred") else l.atom.pred
            for r in prog.rules for l in r.body if not hasattr(l, "op")}
    edb = {p: rows for p, rows in edb.items() if p in used}
    expected = evaluate(prog, edb)
    if device == "mps-unfused":
        device, kw = "mps", {**kw, "fused": False, "hybrid": False}
    elif device == "mps-host":
        device, kw = "mps", {**kw, "resident": False, "hybrid": False}
    eng = Engine(prog, device=device, **kw)
    for p, rows in edb.items():
        eng.add_facts(p, sorted(rows))
    eng.run()
    for p in preds:
        assert eng.tuples(p) == expected.get(p, set()), f"mismatch in {p}"
    if eng.fused and expect_fused:
        assert eng.fused_steps > 0 or eng.resident_strata > 0, "fused path was not exercised"


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(PROGRAMS))
@pytest.mark.parametrize("seed", range(4))
def test_programs(name, seed, device):
    check(PROGRAMS[name], random_edb(random.Random(seed)), device, expect_fused=True)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["points_to", "cross_product_and_assign", "same_generation"])
def test_unpackable_keys_fallback(name, device):
    """max_pack_bits=8 forces the joint-ranking path for multi-column keys."""
    check(PROGRAMS[name], random_edb(random.Random(7)), device, max_pack_bits=8)


def random_program(rng):
    """Random stratified program over edb e/2, f/2, g/1 and idb p0..p3."""
    edb = {"e": 2, "f": 2, "g": 1}
    lines, defined = [], {}
    for k in range(4):
        name, ar = f"p{k}", rng.choice([1, 2, 2, 3])
        defined[name] = ar
        for _ in range(rng.randint(1, 3)):
            preds = dict(edb)
            preds.update({q: a for q, a in defined.items()})  # may use itself → recursion
            vs = ["X", "Y", "Z", "W"]
            body, bound = [], set()
            for _ in range(rng.randint(1, 3)):
                q = rng.choice(list(preds))
                args = []
                for _ in range(preds[q]):
                    r = rng.random()
                    args.append(str(rng.randrange(6)) if r < 0.1 else "_" if r < 0.2 else rng.choice(vs))
                body.append(f"{q}({', '.join(args)})")
                bound |= {a for a in args if a in vs}
            if not bound:
                continue
            bl = sorted(bound)
            if rng.random() < 0.3:
                body.append(f"{rng.choice(bl)} {rng.choice(['<', '!=', '<=', '>'])} {rng.choice(bl + ['3'])}")
            if rng.random() < 0.3:  # negation only on edb → always stratified
                body.append(f"\\+ e({rng.choice(bl)}, {rng.choice(bl + ['_'])})")
            head = ", ".join(rng.choice(bl) for _ in range(ar))
            lines.append(f"{name}({head}) :- {', '.join(body)}.")
    return "\n".join(lines)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("seed", range(60))
def test_random_programs(seed, device):
    rng = random.Random(1000 + seed)
    src = random_program(rng)
    edb = {"e": {(rng.randrange(8), rng.randrange(8)) for _ in range(14)},
           "f": {(rng.randrange(8), rng.randrange(8)) for _ in range(10)},
           "g": {(rng.randrange(8),) for _ in range(4)}}
    check(src, edb, device)


@pytest.mark.parametrize("device", [d for d in DEVICES if d in ("cpu", "mps", "cuda")])
def test_relation_runs_invariants(device):
    """LSM layout: many small inserts keep <= MAX_RUNS geometrically sized runs, and every
    index / key run stays sorted and consistent with the tuple set."""
    from pdl.engine import GROWTH, MAX_RUNS, Codec, Relation
    rng = random.Random(3)
    codec = Codec(12)
    rel = Relation("r", 2, torch.device(device))
    rel.index((1,), codec)  # an index that must be maintained through inserts and merges
    seen, max_runs = set(), 0
    for step in range(300):
        size = rng.choice([1, 2, 5, 40, 300])
        new = {(rng.randrange(4000), rng.randrange(4000)) for _ in range(size)} - seen
        if not new:
            continue
        seen |= new
        rows = torch.tensor(sorted(new), dtype=torch.int64, device=device)
        keys = torch.sort(codec.pack(list(rows.T))).values
        rel.insert(rows, keys, codec)
        max_runs = max(max_runs, len(rel.runs))
        assert len(rel.runs) <= MAX_RUNS
        sizes = [len(r) for r in rel.runs]
        assert all(a > GROWTH * b for a, b in zip(sizes, sizes[1:])), sizes
    assert max_runs >= 3, "test did not exercise multiple runs"
    assert {tuple(r) for r in rel.rows.cpu().tolist()} == seen and len(rel) == len(seen)
    for run in rel.runs:
        k = run.keys.cpu()
        assert torch.equal(k, torch.sort(codec.pack(list(run.rows.T))).values.cpu())
        ik, irows = run.indexes[(1,)]
        assert torch.equal(ik.cpu(), irows[:, 1].cpu()) and bool((ik[1:] >= ik[:-1]).all())


@pytest.mark.parametrize("device", [d for d in DEVICES if d != "mps"])  # "mps" = resident: no LSM runs
def test_many_runs_deep_recursion(device, monkeypatch):
    """Long chain → hundreds of tiny deltas, so joins, probes and fused kernels all see
    relations split across several runs. (Tensor iterations: the small path, which takes
    tiny deltas a tuple at a time, is off.)"""
    import pdl.engine as E
    monkeypatch.setenv("PDL_SMALL", "0")
    src = PROGRAMS["negation_consts_repeats"]
    edge = {(i, i + 1) for i in range(60)} | {(30, 5), (61, 61)}
    seen_runs = []
    orig = E.Relation._add_run   # (every insert adds its rows as a run here)

    def spy(self, *a, **k):
        orig(self, *a, **k)
        seen_runs.append(len(self.runs))

    E.Relation._add_run = spy
    try:
        check(src, {"edge": edge}, device)
    finally:
        E.Relation._add_run = orig
    assert max(seen_runs) >= 3


@pytest.mark.parametrize("name", ["tc_linear", "points_to", "deep_bodies"])
def test_output_overflow_regrow(name):
    """Tiny shared output buffers force the overflow → grow → redo-iteration path."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    import pdl.engine as E
    orig = E.Engine.__init__

    def tiny(self, *a, **k):
        orig(self, *a, **k)
        self.out_cap_init = 4

    E.Engine.__init__ = tiny
    try:
        check(PROGRAMS[name], random_edb(random.Random(11), n=60, m=200), "mps", expect_fused=True)
    finally:
        E.Engine.__init__ = orig


@pytest.mark.parametrize("name", ["tc_linear", "tc_doubling", "points_to", "deep_bodies", "mutual_recursion",
                                  "negation_consts_repeats"])
@pytest.mark.parametrize("seed", range(3))
def test_resident_rollback(name, seed):
    """GPU-resident loop with 16-entry buffers: every stratum overflows repeatedly, so the
    rollback → grow → retry path and proactive growth are exercised."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    import pdl.engine as E
    orig = E.Engine.__init__
    seen = {}

    def small(self, *a, **k):
        orig(self, *a, **k)
        self.resident_small_buffers = True
        self.resident_ccap_max = 64  # also forces iterations to be split into pieces
        seen["e"] = self

    E.Engine.__init__ = small
    try:
        check(PROGRAMS[name], random_edb(random.Random(seed), n=50, m=150), "mps")
    finally:
        E.Engine.__init__ = orig
    e = seen["e"]
    assert e.resident_strata > 0 and e.resident_info["rollbacks"] > 0
    assert e.resident_info["max_pieces"] > 1, "piecewise iterations were not exercised"


SYNC_EXTRA = {
    # recursive relation with base facts: the initial full scan over `path` must not see its
    # body shift, so mid-iteration merges stay off during the initial pass
    "idb_base_facts": """
        path(0, 1). path(1, 2). path(7, 3).
        path(X, Y) :- edge(X, Y).
        path(X, Z) :- path(X, Y), edge(Y, Z).
        far(X, Z) :- path(X, Y), path(Y, Z), X != Z.""",
}


@pytest.mark.parametrize("name", ["tc_linear", "tc_doubling", "same_generation", "points_to", "deep_bodies",
                                  "mutual_recursion", "idb_base_facts"])
@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("small", [False, True])
def test_resident_sync_pieces(name, seed, small):
    """A 32-row head budget forces synchronous-piece iterations with merges between pieces."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    import pdl.engine as E
    orig = E.Engine.__init__
    seen = {}

    def tiny_head(self, *a, **k):
        orig(self, *a, **k)
        self.resident_head_max = 32
        self.resident_small_buffers = small
        seen["e"] = self

    E.Engine.__init__ = tiny_head
    try:
        src = PROGRAMS.get(name) or SYNC_EXTRA[name]
        check(src, random_edb(random.Random(seed), n=50, m=150), "mps")
    finally:
        E.Engine.__init__ = orig
    assert seen["e"].resident_info["sync_iterations"] > 0, "synchronous pieces were not exercised"


INCREMENTAL = ["tc_linear", "tc_doubling", "same_generation", "points_to", "negation_consts_repeats",
               "triangles_cmp", "mutual_recursion", "deep_bodies", "cross_product_and_assign"]


def incremental_check(src, edb, device, rng, batches=3):
    """Load part of the facts, run(), then add the rest in batches with update(); after each
    batch the result must equal a from-scratch reference on all facts so far."""
    prog = parse(src)
    kw = {}
    if device == "mps-unfused":
        device, kw = "mps", {"fused": False, "hybrid": False}
    elif device == "mps-host":
        device, kw = "mps", {"resident": False, "hybrid": False}
    eng = Engine(prog, device=device, **kw)
    preds = {r.head.pred for r in prog.rules}
    used = {getattr(l, "pred", None) or l.atom.pred for r in prog.rules for l in r.body if not hasattr(l, "op")}
    edb = {p: sorted(rows) for p, rows in edb.items() if p in used}
    parts = {p: [rows[i::batches + 1] for i in range(batches + 1)] for p, rows in edb.items()}
    have = {p: set() for p in edb}
    for b in range(batches + 1):
        for p in edb:
            chunk = parts[p][b]
            if chunk:
                eng.add_facts(p, chunk)
                have[p] |= set(chunk)
        eng.run() if b == 0 else eng.update()
        expected = evaluate(prog, have)
        for p in preds:
            assert eng.tuples(p) == expected.get(p, set()), f"mismatch in {p} after batch {b}"
    return eng


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", INCREMENTAL)
@pytest.mark.parametrize("seed", range(2))
def test_incremental_updates(name, seed, device):
    rng = random.Random(500 + seed)
    eng = incremental_check(PROGRAMS[name], random_edb(rng), device, rng)
    assert eng.last_update.get("mode", "").startswith(("incremental", "full"))


@pytest.mark.parametrize("seed", range(25))
def test_incremental_random_programs(seed):
    rng = random.Random(2000 + seed)
    src = random_program(rng)
    edb = {"e": {(rng.randrange(8), rng.randrange(8)) for _ in range(14)},
           "f": {(rng.randrange(8), rng.randrange(8)) for _ in range(10)},
           "g": {(rng.randrange(8),) for _ in range(4)}}
    incremental_check(src, edb, DEVICES[-1] if "mps" in DEVICES else "cpu", rng)


def test_incremental_is_incremental():
    """A monotone program grows incrementally: no stratum is recomputed."""
    eng = incremental_check(PROGRAMS["tc_linear"], random_edb(random.Random(1)), DEVICES[0], random.Random(1))
    assert eng.last_update["mode"] == "incremental" and eng.last_update["recomputed"] == []


@pytest.mark.parametrize("device", ["cpu"] + (["mps"] if torch.backends.mps.is_available() else []))
@pytest.mark.parametrize("floats", [False, True])
def test_integer_overflow_fails(device, floats):
    """Integers are -2^61 <= n < 2^61: arithmetic that would leave the range fails - it never
    wraps around. 2^32 * 2^32 used to give 0. With a float elsewhere in the
    program, whole expressions are evaluated at once (_arith_tree); on MPS by kernels too."""
    src = ("p(2).\np(Y) :- p(X), Y is X * X.\n"
           "q(Y) :- p(X), Y is X * 3 + 1.\n"
           "s(Y) :- p(X), Y is X + 2305843009213693951 - 1.\n"
           + ("w(0.5).\n" if floats else ""))
    from pdl import Engine
    e = Engine(src, device=device)
    e.run()
    assert sorted(v for (v,) in e.tuples("p")) == [2, 4, 16, 256, 65536, 2 ** 32]
    assert sorted(v for (v,) in e.tuples("q")) == sorted(3 * x + 1 for x in [2, 4, 16, 256, 65536, 2 ** 32])
    assert e.tuples("s") == set()   # (every sum reaches 2^61)


def test_reference_overflow_fails():
    from pdl.reference import evaluate
    from pdl.parser import parse
    m = evaluate(parse("p(2).\np(Y) :- p(X), Y is X * X.\n"))
    assert sorted(v for (v,) in m["p"]) == [2, 4, 16, 256, 65536, 2 ** 32]


def test_one_name_several_arities():
    """As in Prolog, path/2 and path/3 are two predicates (complete evaluation, as demand
    evaluation and library(gpu) already had it): the engine keeps them as path/2 and path/3,
    the toplevel queries and prints them by their name."""
    import io
    from pdl import repl
    src = ("edge(a, b). edge(b, c).\npath(X, Y) :- edge(X, Y).\npath(X, Z) :- edge(X, Y), path(Y, Z).\n"
           "path(X, Y, [X, Y]) :- edge(X, Y).\npath(X, Z, [X | P]) :- edge(X, Y), path(Y, Z, P).\n"
           "n(N) :- N is sum(1 : path(a, _)).\nnot3(X) :- path(a, X), \\+ path(a, X, [a, X]).\n")
    e = Engine(src, device="cpu")
    e.run()
    assert e.tuples("path/2") == {("a", "b"), ("b", "c"), ("a", "c")}
    assert len(e.tuples("path/3")) == 3 and e.tuples("n") == {(2,)} and e.tuples("not3") == {("c",)}
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = src.splitlines()
    assert s.answers(["X"], "path(a, X)") == [("b",), ("c",)]
    assert len(s.answers(["P"], "path(a, c, P)")) == 1


def test_facts_given_by_name_go_to_the_predicate_of_their_arity():
    """A page sets an event's facts by its name (typed: typed/3); a view with its own typed/1
    split the name - the facts must still reach typed/3 (Ember Vaults' talk box, 2026-12-01)."""
    e = Engine(":- dynamic typed/3.\ntyped(1) :- go.\ngo.\nsaid(T) :- typed(box, say, T).\n", device="cpu")
    e.set_facts("typed", [("box", "say", "hello")])
    e.run()
    assert e.tuples("said") == {("hello",)} and e.tuples("typed/1") == {(1,)}
    e.set_facts("typed", [], arity=3)
    e.run()
    assert e.tuples("said") == set()
    from pdl.render import atom_text
    assert atom_text("path/3", ["a", "b", "c"]) == "path(a,b,c)"


def test_disjoint_union_undone(monkeypatch):
    """B = A \\/ {I} with I notin A also gives A = B \\ {I} (parser.disjoint_unions): the
    semi-naive variant whose delta is t(J, B) then joins t(J, A) on both arguments, not on J
    alone (4096 x 4096 rows at the top level here: over the small memory budget)."""
    monkeypatch.setenv("PDL_SMALL", "0")
    src = ("a(0, {}).\n"
           "a(J, A) :- a(I, A), I < 12, J is I + 1.\n"
           "a(J, B) :- a(I, A), I < 12, J is I + 1, B is A \\/ {I}.\n"
           "t(12, A) :- a(12, A).\n"
           "t(I, A) :- t(J, A), J is I + 1, I notin A, B is A \\/ {I}, t(J, B).\n")
    e = Engine(src, device="cpu", mem_budget=32 << 20)
    e.run()
    assert len(e.tuples("t")) == sum(1 << i for i in range(13))


def test_disjoint_union_same_answers():
    """The added equation changes no answer: S not within V, overlapping sets, a guard on
    the other operand, and no guard at all, against the reference."""
    from pdl.reference import evaluate
    src = ("v({1, 2, 5}). v({0, 3}). v({}). s({2}). s({2, 5}). s({0, 1}). s({}). c({1}). c({1, 5}). "
           "c({0}). c({}). c({3}). c({1, 2}).\n"
           "p(V, S, A) :- v(V), s(S), A /\\ S #= {}, V is A \\/ S, c(A).\n"
           "q(V, S, A) :- c(A), s(S), S /\\ A #= {}, V is S \\/ A, v(V).\n"
           "r(V, S, A) :- v(V), s(S), V is A \\/ S, c(A).\n")
    ref = evaluate(parse(src))
    e = Engine(src, device="cpu")
    e.run()
    for p in "pqr":
        assert e.tuples(p) == {tuple(t) for t in ref[p]}, p
