"""examples/algebra/04_maltsev/maltsev.view: the page of 04_maltsev.lp (and maltsev.pl) - ternary polymorphisms
satisfying a strong Maltsev condition, for a binary or ternary relation on {0, 1} or {0, 1, 2}.
The page is driven as pdl/web/static/view.js drives it (tests/test_views_misc.py's Page), and
its answers are checked against a search written here in Python: existence, and every witness
table checked directly (the identities, and that it preserves R)."""
import itertools
import random
import re
from pathlib import Path

from test_views_misc import Page, one, t

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "algebra"

# maltsev.pl's ternary conditions: (left side, right side), a side a word over x, y (a term m(...)) or a variable
IDS = {"minority": [("xxy", "y"), ("xyx", "y"), ("yxx", "y")],
       "majority": [("xxy", "x"), ("xyx", "x"), ("yxx", "x")],
       "maltsev": [("xxy", "y"), ("yxx", "y")],
       "wnu3": [("xxy", "xyx"), ("xyx", "yxx"), ("xxx", "x")]}


def code(args, D):   # (maltsev.pl's entry_code: A1 + D A2 + D^2 A3)
    return sum(a * D ** i for i, a in enumerate(args))


def instances(cond, D):
    for lhs, rhs in IDS[cond]:
        for x, y in itertools.product(range(D), repeat=2):
            env = {"x": x, "y": y}
            yield code([env[c] for c in lhs], D), (code([env[c] for c in rhs], D) if len(rhs) == 3 else None), env.get(rhs)


def solve(cond, D, R):
    """A ternary polymorphism of R satisfying cond, as {entry: value}, or None (backtracking over the classes)."""
    k = len(next(iter(R)))
    parent = list(range(D ** 3))

    def find(c):
        while parent[c] != c:
            c = parent[c]
        return c
    fixed = {}
    for c, other, v in instances(cond, D):
        if other is None:
            fixed.setdefault(c, set()).add(v)
        else:
            a, b = find(c), find(other)
            parent[max(a, b)] = min(a, b)
    val = {}
    for c, vs in fixed.items():
        val.setdefault(find(c), set()).update(vs)
    if any(len(v) > 1 for v in val.values()):
        return None
    val = {r: v.pop() for r, v in val.items()}
    scopes = {tuple(find(code([row[j] for row in rows], D)) for j in range(k)) for rows in itertools.product(sorted(R), repeat=3)}
    free = sorted({find(c) for c in range(D ** 3)} - set(val))
    order = {r: i for i, r in enumerate(free)}
    last = {}
    for s in scopes:
        last.setdefault(max(order.get(r, -1) for r in s), []).append(s)
    if any(tuple(val[r] for r in s) not in R for s in last.get(-1, [])):
        return None
    asg = dict(val)

    def bt(i):
        if i == len(free):
            return True
        for v in range(D):
            asg[free[i]] = v
            if all(tuple(asg[r] for r in s) in R for s in last.get(i, [])) and bt(i + 1):
                return True
        del asg[free[i]]
        return False
    return {c: asg[find(c)] for c in range(D ** 3)} if bt(0) else None


def check_witness(cond, D, R, table):
    k = len(next(iter(R)))
    assert sorted(table) == list(range(D ** 3))
    for c, other, v in instances(cond, D):
        assert table[c] == (table[other] if other is not None else v), (cond, c)
    for rows in itertools.product(sorted(R), repeat=3):
        assert tuple(table[code([row[j] for row in rows], D)] for j in range(k)) in R


class Maltsev(Page):
    def __init__(self):
        super().__init__("algebra", "maltsev.view")

    def the(self, pred):   # (a state of one row, one column)
        ((v,),) = self.tuples(pred)
        return v

    def setting(self):
        cond, D, k = self.the("view:cond"), self.the("view:dom"), self.the("view:ar")
        rows = self.tuples("view:r2") if k == 2 else self.tuples("view:r3")
        return cond, D, k, {tuple(r) for r in rows if max(r) < D}

    def verify(self, a):
        """The answer shown is the right one, and its witness table is one."""
        cond, D, k, R = self.setting()
        want = solve(cond, D, R) if R else {}
        shown = {r[1][1]: r[4] for r in a["text"] if isinstance(r[1], tuple) and r[1][0] == "mv"}
        verdict = next(r[4] for r in a["span"] if r[:3] == ("answer", 1, 1)).split()[0].rstrip(":")   # ("Yes: a ...", "No ...")
        assert verdict == ("Yes" if want is not None else "No"), (cond, D, sorted(R))
        if want is not None and R:
            check_witness(cond, D, R, shown)
        elif want is None:
            assert "?" in shown.values() or not self.tuples("view:fv")
        return want is not None

    def press(self, cells):   # (R's tables: slice S, row, column -> the page's coordinates)
        D = self.the("view:dom")
        return self.step(down=[["rel", s * (D + 0.8) + c + 0.5, r + 1.5] for s, r, c in cells])


def test_opens_on_a_maltsev_polymorphism_of_the_3_cycle():
    p = Maltsev()
    a = p.step()
    assert one(a, "title") == "Strong Maltsev conditions"
    assert p.setting() == ("maltsev", 3, 2, {(0, 1), (1, 2), (2, 0)})
    assert p.verify(a)
    assert "12 free" in one(a, "status") and "27 row triples" in one(a, "status")
    assert {r[0] for r in a["region"]} == {"rel", "op", "csp"}
    assert len([r for r in a["node/4"] if r[0] == "csp"]) == 12          # (the free classes)
    assert {r[1] for r in a["curve"]} == {("e", 0, 1), ("e", 1, 2), ("e", 2, 0)}


def test_a_loop_breaks_it_with_three_rows():
    p = Maltsev()
    p.step()
    a = p.press([(0, 0, 0)])                                              # (0, 0) joins R
    assert (0, 0) in p.tuples("view:r2") and not p.verify(a)
    note = next(r[4] for r in a["span"] if r[:3] == ("answer", 3, 1))
    rows = [tuple(map(int, m)) for m in re.findall(r"\((\d),(\d)\)", note)]
    R = p.setting()[3]
    assert note.startswith("rows") and all(r in R for r in rows[:3]) and rows[3] not in R
    assert {r[1] for r in a["arc"]} == {("l", 0)}                       # (the loop drawn)
    a = p.press([(0, 0, 0)])
    assert p.verify(a)


def test_every_preset_and_condition():
    p = Maltsev()
    p.step()
    seen = set()
    for i, preset in enumerate(["c3", "le3", "k3", "eq3", "le2", "ne2", "xor", "horn", "one3", "nae", "add3"], 1):
        a = p.step(chose=[["presets", t("p", i, preset)]])
        for cond in IDS:
            a = p.step(clicked=[["setup", cond]])
            seen.add((preset, cond, p.verify(a)))
    yes = {(pr, c) for pr, c, ok in seen if ok}
    assert ("le3", "majority") in yes and ("le3", "maltsev") not in yes       # (the median; x <= y is not rectangular)
    assert ("xor", "minority") in yes and ("xor", "majority") not in yes      # (affine, not 2-SAT)
    assert ("horn", "wnu3") in yes and ("horn", "majority") not in yes        # (min is a WNU)
    assert not any((pr, c) in yes for pr in ("k3", "one3", "nae") for c in IDS)  # (NP-complete: none)


def test_random_edits():
    rng = random.Random(5)
    p = Maltsev()
    p.step()
    for _ in range(14):
        a = p.step(clicked=[["setup", rng.choice(list(IDS))]])
        a = p.step(clicked=[["setup", t("d", rng.choice([2, 3]))]])
        a = p.step(clicked=[["setup", t("k", rng.choice([2, 2, 3]))]])
        _, D, k, _ = p.setting()
        cells = [tuple([0] + [rng.randrange(D) for _ in range(2)]) if k == 2 else tuple(rng.randrange(D) for _ in range(3))
                 for _ in range(rng.randint(1, 3))]
        for c in dict.fromkeys(cells):
            a = p.press([c])
        p.verify(a)


def test_a_class_touched():
    p = Maltsev()
    p.step()
    p.step(clicked=[["setup", "wnu3"]])
    D = p.the("view:dom")
    a = p.step(down=[["op", 0 * (D + 0.8) + 1 + 0.5, 0 + 1.5]])           # m(0, 0, 1): its class is {001, 010, 100}
    entries = next(r[4] for r in a["span"] if r[:3] == ("class", 2, 2))
    assert entries[0] == "join" and sorted(entries[2]) == ["m(0,0,1)", "m(0,1,0)", "m(1,0,0)"]
    assert {r[0] for r in a["style"] if r[1] == "width" and r[0][0] == "m"} == {("m", 1), ("m", 3), ("m", 9)}   # (the class lit)
    a = p.step(pressed=[["escape"]])
    assert not p.tuples("view:sel")


def test_maltsev_pl_and_lp_name_the_page():
    for f in ("maltsev.pl", "04_maltsev.lp"):
        assert re.search(r"^%! app maltsev\.view$", (EX / "04_maltsev" / f).read_text(), re.M), f
    assert ":- include('04_maltsev.lp')." in (EX / "04_maltsev" / "maltsev.view").read_text()
