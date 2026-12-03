"""examples/algebra: lattices and their Hasse diagrams (01_divisors.lp), and Post's lattice
(02_post.lp) - its clones from their bases, its order, the questions (the clone some functions
generate, the co-clone some relations generate), the relational bases, and the lattice modulo
clone and minion homomorphisms. The queries written in the files keep their answers; the
signatures and relational bases are checked against brute-force preservation in numpy, and the
minion classes against Bodirsky and Vucaj's classification."""
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

from pdl.engine import Engine
from pdl.parser import Compound

ROOT = Path(__file__).resolve().parents[1]
ORDER = ROOT / "examples" / "algebra"


@pytest.mark.parametrize("name", ["01_divisors/01_divisors.lp", "02_post/02_post.lp"])
def test_order_examples_answer_as_written(name):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_tour import answers_of, queries
    qs = queries(ORDER / name)
    assert qs
    got = answers_of(ORDER / name, [g for _, g, _ in qs], "cpu")
    for (i, goal, want), ans in zip(qs, got):
        assert ans == want, f"{name}:{i + 1}: ?- {goal}"


def lattice(use):
    src = (ORDER / "01_divisors" / "01_divisors.lp").read_text().replace("use(divisors).", f"use({use}).")
    e = Engine(src, device="cpu")
    e.run()
    return e


def test_partitions_are_a_lattice_but_not_modular():
    e = lattice("partitions")
    assert len(e.tuples("elem")) == 15 and len(e.tuples("cover")) == 31   # (the Bell number B4; Π4's covers)
    assert e.tuples("lattice#0") and not e.tuples("modular#0") and not e.tuples("distributive#0")
    labels = {p: text(t) for p, t in e.tuples("label")}
    x, y, z = sorted(e.tuples("unmodular"), key=str)[0]
    assert (labels[x], labels[y], labels[z]) == ("12|3|4", "13|24", "12|34")   # (a pentagon)
    assert {labels[a] for (a,) in e.tuples("lattice_atom")} == {"12|3|4", "13|2|4", "14|2|3", "1|23|4", "1|24|3", "1|2|34"}


# ---------------------------------------------------------------------------- Post's lattice
@pytest.fixture(scope="module")
def post():
    e = Engine((ORDER / "02_post" / "02_post.lp").read_text(), device="cpu")
    e.run()
    return e


def text(v):
    return getattr(v, "text", v)


def names(e):
    return {c: text(t) for c, t in e.tuples("name")}


def kof(c):
    return c.args[0] if isinstance(c, Compound) else None


def test_the_lattice(post):
    n = names(post)
    assert len(post.tuples("clone")) == 38 + 8 * 5 and not post.tuples("twins")
    covers = post.tuples("cover")
    assert {n[c] for c, d in covers if d == "bf"} == {"R₀", "R₁", "M", "D", "L"}           # Post's maximal clones
    assert {n[d] for c, d in covers if c == "i2"} == {"I₀", "I₁", "N₂", "E₂", "V₂", "D₂", "L₂"}   # the minimal ones
    sub = post.tuples("sub")
    for k in range(2, 6):   # the chains descend to their limits
        assert (Compound("s0", (k + 1,)), Compound("s0", (k,))) in sub and ("s0", Compound("s0", (k,))) in sub
        assert (Compound("s00", (k,)), Compound("s02", (k,))) in sub and (Compound("s00", (k,)), "m2") in sub
    dual = {(n[a], n[b]) for a, b in post.tuples("dual")}
    assert {("R₀", "R₁"), ("V₀", "E₁"), ("S₀₂³", "S₁₂³"), ("D", "D"), ("M", "M")} <= dual
    smallest = {f: n[c] for f, c in post.tuples("smallest") if isinstance(f, str)}
    assert {f: smallest[f] for f in ("and", "or", "xor", "eqv", "neg", "maj", "majn", "majnn", "xor3", "xor3n",
                                      "imp", "nimp", "or_and", "and_or", "or_andn", "and_orn")} == {
        "and": "E₂", "or": "V₂", "xor": "L₀", "eqv": "L₁", "neg": "N₂", "maj": "D₂", "majn": "D₁", "majnn": "D",
        "xor3": "L₂", "xor3n": "L₃", "imp": "S₀", "nimp": "S₁", "or_and": "S₀₀", "and_or": "S₁₀",
        "or_andn": "S₀₂", "and_orn": "S₁₂"}


def preserves(table, n, tuples, m):
    """Brute force: f (n-ary truth table) applied column by column to every choice of n tuples."""
    T = np.array([[(t >> j) & 1 for j in range(m)] for t in tuples])
    idx = np.array(list(itertools.product(range(len(tuples)), repeat=n)))
    words = sum(T[idx[:, i]] << i for i in range(n))            # (choices, m): f's input per column
    out = np.asarray(table)[words]
    img = (out << np.arange(m)).sum(1)
    return set(img.tolist()) <= set(tuples)


def test_signatures_and_relational_bases_agree_with_brute_force(post):
    # for every clone with a finite relational base and every function of arity 1 to 3: the
    # function is in the clone (by the signatures) iff it preserves the base (by brute force)
    rels = {}
    for r, t in post.tuples("tup"):
        rels.setdefault(r, []).append(t)
    arity = {r: m for r, m, _ in post.tuples("rel")}
    inside = post.tuples("inside")
    funcs = sorted(f for (f,) in post.tuples("func") if isinstance(f, Compound) and f.functor == "t" and f.args[0] <= 3)
    assert len(funcs) == 4 + 16 + 256
    rbase = {}
    for c, r in post.tuples("rbase"):
        rbase.setdefault(c, []).append(r)
    checked = 0
    memo = {}
    for c, rs in rbase.items():
        if any(r not in rels or arity[r] > 4 for r in rs):
            continue   # (the limits' infinite bases, and ORᵏ beyond k = 4)
        for f in funcs:
            n, code = f.args
            key = (code, n)
            table = [(code >> x) & 1 for x in range(1 << n)]
            ok = all(memo.setdefault((key, r), preserves(table, n, sorted(rels[r]), arity[r])) for r in rs)
            assert ok == ((f, c) in inside), (names(post)[c], f)
        checked += 1
    assert checked == 54   # (every clone but the 8 limits and the families' k = 5, 6)


def test_relational_bases_generate_their_co_clones(post):
    # Pol of each relational base, computed (all base functions, any arity), is the clone again
    todo = [c for (c,) in post.tuples("clone")
            if not (isinstance(c, str) and c.startswith("s")) and (kof(c) is None or kof(c) <= 4)]
    post.set_facts("verify", [(c,) for c in todo])
    post.run()
    try:
        assert {c for (c,) in post.tuples("checked")} == set(todo) and not post.tuples("wrong")
    finally:
        post.set_facts("verify", [], arity=1)
        post.run()


MINION = [   # Bodirsky, Vucaj 2020, Theorem 3.22: the classes without a constant (with k = 2..6)
    {"I₂", "N₂"}, {"E₂", "V₂"}, {"D₂"}, {"L₂", "L₃"}, {"D", "D₁"}, {"S₀₀", "S₁₀"}, {"S₀₂", "S₁₂"},
    {"M₂", "S₀₀²", "S₁₀²"}, {"R₂"}] + [{f"S₀₀{s}", f"S₁₀{s}"} for s in "³⁴⁵⁶"] + [{f"S₀₂{s}", f"S₁₂{s}"} for s in "²³⁴⁵⁶"]


def classes(e, k):
    n = names(e)
    out = {}
    for kk, c, r in e.tuples("rep"):
        if kk == k:
            out.setdefault(r, set()).add(n[c])
    return out


def test_minion_classes_are_bodirsky_vucaj(post):
    cls = classes(post, "minion")
    top = cls.pop("bf")
    assert sorted(map(sorted, cls.values())) == sorted(map(sorted, MINION))
    with_constant = {names(post)[c] for (c,) in post.tuples("has_constant")}
    assert top == with_constant | {"BF"}
    # the order of the classes: their chains, and two incomparable pairs (Prop. 3.9)
    le = post.tuples("le")
    assert ("minion", Compound("s00", (4,)), Compound("s00", (3,))) in le and ("minion", "s10", "s12") in le
    assert ("minion", "d2", "e2") not in le and ("minion", "e2", "d2") not in le
    assert ("minion", "l2", "d2") not in le and ("minion", "d1", "r2") in le
    assert not post.tuples("clash")   # (no collapse breaks an identity its maps keep)


def test_clone_homomorphisms_merge_less(post):
    cls = classes(post, "chom")
    sets = sorted(map(sorted, cls.values()))
    assert ["D", "D₁"] not in sets and ["D"] in sets and ["D₁"] in sets   # (m(x,¬x,y) ≈ y and m(x,x,y) ≈ x)
    assert ["L₂", "L₃"] in sets and ["I", "I₀", "I₁", "N"] in sets and ["E", "V"] in sets
    assert len(cls) == 41   # (78 clones: 37 dual pairs and the self-dual ones, then five collapses)
    seps = post.tuples("separates")
    assert ("minion", "d2", "e2", "quasi_majority") in seps and ("chom", "d2", "l2", "majority") in seps
    assert ("minion", "d2", "l2", "majority") not in seps   # (not height 1)


def test_questions(post):
    n = names(post)
    def ask(funs=(), rels=()):
        post.set_facts("ask_fun", [(i, k, code) for i, (k, code) in enumerate(funs)], arity=3)
        post.set_facts("ask_rel", [(i, m, t) for i, (m, ts) in enumerate(rels) for t in ts], arity=3)
        post.run()
        gen = [n[c] for (c,) in post.tuples("generated")]
        pol = [n[c] for g, c in post.tuples("pol") if g == "asked"]
        return gen, pol
    try:
        assert ask([(3, 0b11101000)]) == (["D₂"], [])                       # majority
        assert ask([(3, 0b11101000), (2, 0b0110)]) == (["R₀"], [])          # majority and ⊕
        at_least_two_of_five = sum(1 << x for x in range(32) if bin(x).count("1") >= 2)
        assert ask([(5, at_least_two_of_five)]) == (["S₀₀⁴"], [])           # h₄ᵈ: its chain's fourth clone
        assert ask(rels=[(3, [1, 2, 4])]) == ([], ["I₂"])                    # 1-in-3: every relation
        assert ask(rels=[(2, [1, 2, 3])]) == ([], ["S₀²"])                   # x ∨ y
        assert ask(rels=[(2, [1, 2, 3]), (1, [0])]) == ([], ["S₀₂²"])        # ... and x = 0
        assert ask(rels=[(3, [m for m in range(8) if bin(m).count("1") % 2 == 0])]) == ([], ["L₀"])   # x⊕y⊕z = 0: 000 in it, 111 not
    finally:
        ask()


def test_the_page_pipeline():
    # a page's session: run once for the lattice, then with the questions (post.view: tests/test_view.py)
    sys.path.insert(0, str(ROOT))
    from pdl.web.server import Workspace
    w = Workspace(ORDER, "cpu")
    sid = w.open_session("02_post.lp")["id"]
    a = w.run_session(sid, {"ask_fun": [], "ask_rel": []}, ["clone", "rep", "qcover", "qendless", "construction", "at"])["answers"]
    assert len(a["clone"]) == 78 and {r[0] for r in a["construction"]} == {"incl", "chom", "minion"}
    assert sum(1 for r in a["qcover"] if r[0] == "minion") < sum(1 for r in a["qcover"] if r[0] == "incl")
    assert any(r[0] == "incl" for r in a["qendless"])
    b = w.run_session(sid, {"ask_fun": [[1, 2, 8]], "ask_rel": [[2, 2, 0], [2, 2, 3]]}, ["generated", "pol"])["answers"]
    assert b["generated"] == [["e2"]] and ["asked", "bf"] in b["pol"]   # (∧; equality: every clone preserves it)
    d = w.evaluation("01_divisors.lp").data
    assert [v["kind"] for v in d["views"][:2]] == ["app", "hasse"] and d["error"] is None   # (its page, divisors.view, first)
    assert d["views"][0]["params"]["src"] == "divisors.view"


def test_tame_congruence_types(post):
    # the type of ({0,1}; C)'s one prime quotient, by its polynomial clone C ∨ I
    n = names(post)
    tct = {n[c]: t for c, t in post.tuples("tct")}
    assert {c: tct[c] for c in ("I₂", "N", "L₂", "L", "BF", "R₂", "D", "D₂", "M₂", "S₀₀", "S₁₀³", "V₂", "E")} == {
        "I₂": 1, "N": 1, "L₂": 2, "L": 2, "BF": 3, "R₂": 3, "D": 3, "D₂": 4, "M₂": 4, "S₀₀": 4, "S₁₀³": 4, "V₂": 5, "E": 5}
    assert not post.tuples("type_clash")   # (A's own type is never one its variety omits)
    may = {}
    for c, t in post.tuples("may_type"):
        may.setdefault(n[c], set()).add(t)
    assert may["D₁"] == {3} and may["L₂"] == {2, 3} and may["V₂"] == {3, 4, 5} and may["I₂"] == {1, 2, 3, 4, 5}


def test_congruence_conditions_are_the_known_ones(post):
    # the Maltsev conditions, found by search among each clone's ternary (and 4-ary WNU) terms,
    # agree with what is known of two-element algebras
    n = names(post)
    sub = post.tuples("sub")
    sat = {}
    for c, v in post.tuples("satisfies"):
        sat.setdefault(v, set()).add(c)
    for (k,) in post.tuples("clone"):
        has = lambda c: (c, k) in sub
        assert (k in sat["cp"]) == has("l2"), n[k]                                    # a Maltsev term: x⊕y⊕z
        assert (k in sat["taylor"]) == (not (k, "n") in sub), n[k]                    # omits 1: not essentially unary
        assert (k in sat["sdmeet"]) == (has("e2") or has("v2") or has("d2")), n[k]    # bounded width
        assert (k in sat["cd"]) == (has("d2") or has("s00") or has("s10")), n[k]      # NU, or the limits' Jónsson terms
        assert (k in sat["cm"]) == (k in sat["cd"] or k in sat["cp"]), n[k]
        assert (k in sat["npermutable"]) == (has("l2") or has("s02") or has("s12")), n[k]
    perm = {n[c]: m for c, m in post.tuples("permutable")}
    assert perm["L₂"] == 2 and perm["S₀"] == 3 and perm["S₁₂³"] == 3            # implication algebras: 3-permutable
    jon = {n[c]: m for c, m in post.tuples("jonsson")}
    assert jon["D₂"] == 2 and jon["S₀₂"] == 3 and jon["S₁₀"] == 4 and jon["S₁₀²"] == 2   # x∧(y∨z): CD, no NU term


def complexity_classes(e, problem):
    n = names(e)
    out = {}
    for p, c, x in e.tuples("complexity"):
        if p == problem and not (isinstance(c, Compound) and c.args[0] > 3):   # (k = 2, 3 of each chain)
            out.setdefault(x, set()).add(n[c])
    return out


def test_complexity_classifications(post):
    # each problem's classification, as its source states it, on every clone (once each)
    assert not post.tuples("unclassified") and not post.tuples("ambiguous")
    sat = complexity_classes(post, "sat")   # Allender, Bauland, Immerman, Schnoor, Vollmer 2009
    assert sat["np"] == {"I₂", "N₂"} and sat["ptime_c"] == {"E₂", "V₂"} and sat["parityl"] == {"L₂", "L₃"}
    assert sat["logspace"] == {"D", "D₁"}
    assert sat["nl"] == {"D₂", "M₂", "S₀₀", "S₀₀²", "S₀₀³", "S₁₀", "S₁₀²", "S₁₀³"}
    assert sat["aczero"] == {"R₂", "S₀₂", "S₀₂²", "S₀₂³", "S₁₂", "S₁₂²", "S₁₂³"}
    assert "BF" in sat["trivial"] and "I₀" in sat["trivial"] and "S₀₁²" in sat["trivial"]
    hard = {"I₂", "I₀", "I₁", "I", "N₂", "N"}   # Pol(Γ) without ∧, ∨, majority or minority
    assert complexity_classes(post, "qbf")["pspace"] == hard and complexity_classes(post, "surj")["np"] == hard
    assert complexity_classes(post, "count")["fp"] == {"BF", "R₀", "R₁", "R₂", "L", "L₀", "L₁", "L₂", "L₃", "D", "D₁"}
    # abduction with a set of positive atoms to explain: Nordh, Zanuttini 2008, Table 3, PosTerms
    s1 = lambda *n: {f"S{i}{e}" for i in n for e in ("", "²", "³")}
    pabd = complexity_classes(post, "pabd")
    assert pabd["conp"] == {"N", "I", "I₁"} and pabd["sigma2"] == {"N₂", "I₀", "I₂"}
    assert pabd["np"] == {"D₂", "L₀", "L₂", "L₃", "E₀", "E₂"} | s1("₁₀", "₁₁")   # bijunctive, affine, Horn
    sym = complexity_classes(post, "symabd")
    assert sym["sigma2"] == hard
    assert sym["np"] == {"D₂", "E₀", "E₂", "V", "V₀", "V₁", "V₂"} | s1("₀", "₀₀", "₀₁", "₀₂", "₁₀", "₁₁")
    # SAT keeps its complexity on the classes of both constructions (the others are not asked to)
    assert not post.tuples("mixed")
    assert {p for k, p in post.tuples("keeps_complexity") if k != "incl"} == {"sat"}


def test_post_drawing(post):
    # one place per clone, the covers going up, mirror symmetric under duality, the groups together
    at = {}
    for c, x, y in post.tuples("at"):
        assert c not in at
        at[c] = (x, y)
    assert set(at) == {c for (c,) in post.tuples("clone")}
    assert all(at[c][1] > at[d][1] for c, d in post.tuples("cover"))
    for c, d in post.tuples("dual"):
        assert at[d][0] == 1000 - at[c][0] and at[d][1] == at[c][1]
    n = {v: c for c, v in names(post).items()}
    col = lambda *cs: {at[n[c]][0] for c in cs}
    assert col("N", "N₂") == col("D", "D₁", "D₂") == col("L", "L₃", "L₂", "I", "I₂", "BF") == {500}
    assert at[n["V₁"]][1] == at[n["V₀"]][1] and at[n["L₁"]][1] == at[n["L₃"]][1] == at[n["L₀"]][1]


def test_quotients_are_drawn_as_hasse_diagrams(post):
    # each class above every class it covers: levels from the quotient order itself
    lv = {(k, r): y for k, r, y in post.tuples("qlevel")}
    for k, a, b in post.tuples("qcover"):
        if k != "incl":
            assert lv[(k, a)] > lv[(k, b)], (k, a, b)   # (y grows downwards: the lower class lower)
