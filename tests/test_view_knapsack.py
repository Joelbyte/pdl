"""The page of examples/lp/knapsack_bound/knapsack_bound.pl (knapsack_bound.view, over knapsack_bound.lp): opened as pdl web
opens it, a few steps taken as the page takes them, and the scene checked against brute force
and against knapsack_bound.pl's bound - the (max, +) table, the optimum under the conflicts, and the
branches the bound keeps and cuts."""
import itertools
import re

from test_views_misc import EX, Page, one, t


def state(p):
    items = sorted(p.tuples("item"))
    (k,), = p.tuples("cap")
    return [w for _, w, _ in items], [u for _, _, u in items], k, sorted(p.tuples("view:conflict"))


def brute(ws, us, k, cs):   # (the best value: every choice tried)
    n = len(ws)
    return max(sum(u for u, x in zip(us, xs) if x) for xs in itertools.product((0, 1), repeat=n)
               if sum(w for w, x in zip(ws, xs) if x) <= k and all(not (xs[a - 1] and xs[b - 1]) for a, b in cs))


def bound_table(ws, us, k):   # (knapsack_bound.pl's bound: items I..N within C, the conflicts ignored)
    n = len(ws)
    b = {(n + 1, c): 0 for c in range(k + 1)}
    for i in range(n, 0, -1):
        for c in range(k + 1):
            b[i, c] = max(b[i + 1, c], b[i + 1, c - ws[i - 1]] + us[i - 1] if c >= ws[i - 1] else 0)
    return b


def search(ws, us, k, cs, best):   # (the feasible branches, and those the bound keeps: P + bound >= best all the way down)
    n, b = len(ws), bound_table(ws, us, k)
    level = [(0, k, 0, b[1, k] >= best)]
    feasible, kept = 1, int(level[0][3])
    for d in range(n):
        j, new = d + 1, []
        for m, r, p, ok in level:
            kids = [(2 * m, r, p)]
            if ws[d] <= r and all(not (m >> (j - 1 - i)) & 1 for i, jj in cs if jj == j):
                kids.append((2 * m + 1, r - ws[d], p + us[d]))
            new += [(m1, r1, p1, ok and p1 + b[j + 1, r1] >= best) for m1, r1, p1 in kids]
        level = new
        feasible += len(level)
        kept += sum(ok for *_, ok in level)
    return feasible, kept


def check(p, a):
    ws, us, k, cs = state(p)
    best = brute(ws, us, k, cs)
    assert next(r[4] for r in a["span"] if r[:3] == ("best", 1, 1)) == best
    assert {(i, c): v for i, c, v in p.tuples("bound")} == bound_table(ws, us, k)
    feasible, kept = search(ws, us, k, cs, best)
    assert f"kept {kept} of {feasible} branches" in one(a, "status")
    taken = {i for (i,) in p.tuples("view:in_opt")}
    assert sum(ws[i - 1] for i in taken) <= k and sum(us[i - 1] for i in taken) == best
    assert all(not (a_ in taken and b_ in taken) for a_, b_ in cs)
    return best


def test_knapsack_view():
    p = Page("lp", "knapsack_bound.view")
    a = p.step()
    assert one(a, "title") == "Knapsack with conflicts"
    assert check(p, a) == 56 and "best 56 (bound 57)" in one(a, "status")
    assert {r[1] for r in a["cells"]} == {"space"}                             # (one bit: the table its numbers alone)
    values = [r for r in a["text"] if isinstance(r[1], tuple) and r[1][0] == "v"]
    assert len(values) == 11 * 21                                              # (rows bound(1..11, ·), columns 0..20)
    p.step(clicked=[["node", t("it", 9)]])                                    # (a conflict: #9 then #10)
    a = p.step(clicked=[["node", t("it", 10)]])
    assert (9, 10) in p.tuples("view:conflict") and "4 conflicts" in one(a, "status")
    check(p, a)
    a = p.step(slid=[["sack", "cap", 27]])                                    # (more room)
    assert "capacity 27" in one(a, "status")
    check(p, a)
    a = p.step(slid=[["items", t("w", 3), 2]])                                # (#3 lighter)
    check(p, a)
    a = p.step(clicked=[["sack", "more"]])                                    # (an eleventh item)
    assert "11 items" in one(a, "status")
    check(p, a)
    a = p.step(clicked=[["conf", t("c", 1, 3)]])                              # (a conflict gone, by its link)
    assert (1, 3) not in p.tuples("view:conflict")
    check(p, a)
    a = p.step(clicked=[["sack", "reset"]])
    assert check(p, a) == 56


def test_knapsack_view_branch_and_cell():
    p = Page("lp", "knapsack_bound.view")
    p.step()
    (tw,), = p.tuples("view:tw")
    a = p.step(down=[["search", -2.0 - tw + 0.5, 0.5]])                        # (the root: kept)
    lines = {r[1:3]: r[4] for r in a["span"] if r[0] == "branch"}
    assert lines[(3, 1)] == "bound(1, 20)" and lines[(3, 2)] == 57 and lines[(4, 1)].endswith("kept, its children looked at")
    assert a["line"] and a["line"][0][1] == "reads"                          # (the root reads the cell (0, 20))
    cut = sorted(p.tuples("view:cut"))[0]                                     # (a branch the bound cuts)
    d, m = cut
    a = p.step(down=[["search", -2.0 - tw + tw * (m + 0.5) / 2 ** d, d + 0.5]])
    verdict = next(r[4] for r in a["span"] if r[:3] == ("branch", 4, 1))
    assert "< 56: cut" in verdict
    a = p.step(down=[["search", 20.5, 0.5]])                                  # (a cell: bound(1, 20))
    lines = {r[1:3]: r[4] for r in a["span"] if r[0] == "branch"}
    assert lines[(1, 1)] == "bound(1, 20)" and lines[(1, 2)] == 57
    walk = {i for (i,) in p.tuples("view:by_bound")}                           # (its own choice: worth the bound)
    ws, us, k, _ = state(p)
    assert sum(ws[i - 1] for i in walk) <= 20 and sum(us[i - 1] for i in walk) == 57
    a = p.step(pressed=[["escape"]])
    assert ("branch", 0, 1, "note", "click a branch of the tree, or a cell of the table") in a["span"]


def test_knapsack_view_is_knapsack_pl_page():
    for f in ("knapsack_bound.pl", "knapsack_bound.lp"):
        assert re.search(r"^%! app knapsack_bound\.view$", (EX / "lp" / "knapsack_bound" / f).read_text(), re.M), f
    assert "gpu_program(kbound, ['knapsack_bound.lp'" in (EX / "lp" / "knapsack_bound" / "knapsack_bound.pl").read_text()
    a = Page("lp", "knapsack_bound.view").step()
    assert a.get("title") and a.get("subtitle") and a.get("status") and a.get("node/4") and a.get("cells")
