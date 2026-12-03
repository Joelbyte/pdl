"""The page of examples/prolog/constraints/constraints.pl (constraints.view, beside constraints.lp): opened
as pdl web opens it and driven as the page drives it (tests/test_views_misc.py's Page), its
knapsack table checked against every subset of the items, its graph against reachability."""
import itertools
import re

from test_views_misc import EX, Page, one, spans, t


def table(items):   # best(I ; W, V): the best value of a subset of items 1..I weighing exactly W (0..10)
    out = {}
    for i in range(len(items) + 1):
        for k in range(i + 1):
            for sub in itertools.combinations(items[:i], k):
                w, v = sum(x[0] for x in sub), sum(x[1] for x in sub)
                if w <= 10:
                    out[(i, w)] = max(out.get((i, w), v), v)
    return out


def fanout(links, x):
    seen, todo = set(), [b for a, b in links if a == x]
    while todo:
        y = todo.pop()
        if y not in seen:
            seen.add(y)
            todo += [b for a, b in links if a == y]
    return len(seen)


def shown(p):
    return {(i, w): v for i, w, v in p.tuples("view:table_best")}


def taken(p):
    return {i for (i,) in p.tuples("view:taken")}


def test_page_is_constraints_pl_page():
    for f in ("constraints.pl", "constraints.lp"):
        assert re.search(r"^%! app constraints\.view$", (EX / "prolog" / "constraints" / f).read_text(), re.M)


def test_constraints_view():
    items = [(3, 4), (4, 5), (2, 3), (5, 8)]
    links = {("a", "b"), ("b", "c"), ("a", "c"), ("c", "d")}
    p = Page("prolog", "constraints.view")
    a = p.step()
    assert one(a, "title") == "Asked from Prolog" and a.get("subtitle")
    assert {r[0] for r in a["region"]} == {"table", "graph"} and len(a["node/4"]) == 6
    assert shown(p) == table(items)
    # constraints.pl's queries: best(4, 10, V) (V = 15: items 1, 3, 4), fanout(a, N) (N = 3)
    ask = spans(a, "ask")
    assert (1, 2, "hot", "V = 15") in ask and (1, 3, "note", "items 1, 3, 4") in ask and taken(p) == {1, 3, 4}
    assert (2, 2, "hot", "N = 3") in ask and "best(4, 10, V): V = 15" in one(a, "status")
    assert {(x, n) for x, n in p.tuples("view:fanout")} == {(x, fanout(links, x)) for x in "abc"}

    a = p.step(down=[["table", 6.5, 3.5]])                         # (a cell: ?- best(3, 6, V).)
    assert "best(3, 6, V): V = 8 (items 2, 3)" in one(a, "status") and taken(p) == {2, 3}
    a = p.step(down=[["table", 1.5, 2.5]])                         # (no choice weighs 1: false)
    assert ("ask", 1, 2, "strong", "false.") in a["span"]
    p.step(pressed=[["arrowleft"]])
    a = p.step(pressed=[["arrowleft"]])                            # (W stays 0: no negative weight)
    assert "best(2, 0, V): V = 0" in one(a, "status")

    p.step(down=[["table", 10.5, 4.5]])
    items[0] = (5, 4)
    a = p.step(slid=[["items", t("w", 1), 5]])                     # (item 1 weighs 5 now)
    assert shown(p) == table(items) and "best(4, 10, V): V = 12 (items 1, 4)" in one(a, "status")
    items.append((2, 3))
    p.step(clicked=[["items", "more"]])
    assert shown(p) == table(items) and len(p.tuples("view:stages")) == 1
    items = items[:3]
    p.step(clicked=[["items", "less"]])
    a = p.step(clicked=[["items", "less"]])
    assert shown(p) == table(items) and "best(3, 10, V)" in one(a, "status")   # (the query's row follows)
    p.step(clicked=[["items", "reset"]])
    assert shown(p) == table([(3, 4), (4, 5), (2, 3), (5, 8)])

    a = p.step(clicked=[["node", "c"]])                            # (?- fanout(c, N).)
    assert "fanout(c, N): N = 1" in one(a, "status")
    links.add(("d", "a"))
    a = p.step(clicked=[["links", t("l", "d", "a")]])              # (a cycle: c reaches itself)
    assert f"fanout(c, N): N = {fanout(links, 'c')}" in one(a, "status")
    assert {(x, n) for x, n in p.tuples("view:fanout")} == {(x, fanout(links, x)) for x in "abcd"}
    a = p.step(clicked=[["links", "clear"]])
    assert "fanout(c, N): false" in one(a, "status") and not p.tuples("view:fanout")
    a = p.step(clicked=[["links", "reset"]])
    assert "fanout(c, N): N = 1" in one(a, "status")
