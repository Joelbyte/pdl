"""Random CLP(FD) models for differential testing of library(fastfd), with an independent
brute-force oracle (clpfd itself has bugs: see tests/test_fastfd.py).

model(rng) -> (vars, lines, check): lines are Prolog goals; check(assignment) evaluates the
model on a dict var -> int with clpfd's semantics: a top-level comparison whose expressions
are undefined (division by zero) fails; inside reification such a comparison is false.
"""
import itertools
import random


def tdiv(a, b):                     # // : truncating
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def fdiv(a, b):                     # div : flooring
    return a // b


def fmod(a, b):                     # mod : sign of the divisor
    return a - b * (a // b)


def frem(a, b):                     # rem : sign of the dividend
    return a - b * tdiv(a, b)


def expr(rng, vs, depth=0):
    """(text, f) with f(env) -> int, or None when undefined."""
    r = rng.random()
    if depth > 1 or r < 0.35:
        v = rng.choice(vs)
        return v, (lambda e, v=v: e[v])
    if r < 0.45:
        c = rng.randint(-3, 5)
        return str(c), (lambda e, c=c: c)
    op = rng.choice(["+", "-", "*", "lin", "abs", "min", "max", "mod", "rem", "//", "div", "^"])
    (ta, fa), (tb, fb) = expr(rng, vs, depth + 1), expr(rng, vs, depth + 1)

    def lift(g):
        def f(e):
            x, y = fa(e), fb(e)
            return None if x is None or y is None else g(x, y)
        return f

    def divlike(g):
        return lift(lambda x, y: None if y == 0 else g(x, y))

    if op == "lin":
        k = rng.choice([-2, -1, 2, 3])
        return f"{k}*({ta})", (lambda e: None if fa(e) is None else k * fa(e))
    if op == "abs":
        return f"abs({ta})", (lambda e: None if fa(e) is None else abs(fa(e)))
    if op == "min":
        return f"min({ta},{tb})", lift(min)
    if op == "max":
        return f"max({ta},{tb})", lift(max)
    if op == "mod":
        return f"({ta}) mod ({tb})", divlike(fmod)
    if op == "rem":
        return f"({ta}) rem ({tb})", divlike(frem)
    if op == "//":
        return f"({ta}) // ({tb})", divlike(tdiv)
    if op == "div":
        return f"({ta}) div ({tb})", divlike(fdiv)
    if op == "^":
        k = rng.randint(0, 3)
        return f"({ta})^{k}", (lambda e: None if fa(e) is None else fa(e) ** k)
    g = {"+": lambda x, y: x + y, "-": lambda x, y: x - y, "*": lambda x, y: x * y}[op]
    return f"({ta}) {op} ({tb})", lift(g)


CMPS = {"#=": lambda a, b: a == b, "#\\=": lambda a, b: a != b, "#<": lambda a, b: a < b,
        "#>": lambda a, b: a > b, "#=<": lambda a, b: a <= b, "#>=": lambda a, b: a >= b}


def comparison(rng, vs):
    """(text, f) with f(env) -> True, False, or None (undefined)."""
    op = rng.choice(list(CMPS))
    (ta, fa), (tb, fb) = expr(rng, vs), expr(rng, vs)

    def f(e):
        a, b = fa(e), fb(e)
        return None if a is None or b is None else CMPS[op](a, b)
    return f"{ta} {op} {tb}", f


def formula(rng, vs, depth=0):
    """(text, f) with f(env) -> bool (reified: undefined comparisons are false)."""
    r = rng.random()
    if depth > 1 or r < 0.5:
        if rng.random() < 0.2:
            v, lo = rng.choice(vs), rng.randint(-2, 3)
            hi = lo + rng.randint(0, 3)
            return f"{v} in {lo} .. {hi}", (lambda e: lo <= e[v] <= hi)
        t, f = comparison(rng, vs)
        return t, (lambda e: f(e) is True)
    op = rng.choice(["#/\\", "#\\/", "#==>", "#<==", "#<==>", "#\\"])
    (ta, fa), (tb, fb) = formula(rng, vs, depth + 1), formula(rng, vs, depth + 1)
    g = {"#/\\": lambda a, b: a and b, "#\\/": lambda a, b: a or b, "#==>": lambda a, b: (not a) or b,
         "#<==": lambda a, b: a or not b, "#<==>": lambda a, b: a == b, "#\\": lambda a, b: a != b}[op]
    return f"({ta}) {op} ({tb})", (lambda e: g(fa(e), fb(e)))


def model(rng):
    n = rng.randint(2, 5)
    vs = [f"X{i}" for i in range(n)]
    lines, checks, doms = [], [], {}
    for v in vs:
        lo = rng.randint(-3, 2)
        hi = lo + rng.randint(1, 5)
        doms[v] = range(lo, hi + 1)
        lines.append(f"{v} in {lo} .. {hi}")
    for _ in range(rng.randint(1, 4)):
        kind = rng.choice(["cmp", "cmp", "reif", "bool", "neg", "table", "ad", "adst", "element",
                           "gcc", "sum", "scalar", "cumulative", "circuit", "serialized", "lex",
                           "chain", "automaton"])
        if kind == "cmp":
            t, f = comparison(rng, vs)
            lines.append(t); checks.append(lambda e, f=f: f(e) is True)
        elif kind == "reif":
            b = f"B{len(lines)}"
            t, f = formula(rng, vs)
            lines.append(f"{b} #<==> ({t})")
            checks.append(lambda e, f=f, b=b: e[b] == int(f(e)))
            vs = vs + [b]
            doms[b] = range(0, 2)
        elif kind == "bool":
            t, f = formula(rng, vs)
            lines.append(t)          # (posted as true, total and reified semantics agree)
            checks.append(lambda e, f=f: f(e))
        elif kind == "neg":
            t, f = formula(rng, vs)
            lines.append(f"#\\ ({t})"); checks.append(lambda e, f=f: not f(e))
        elif kind == "table":
            k = rng.randint(1, min(3, len(vs)))
            xs = rng.sample(vs, k)
            tuples = sorted({tuple(rng.randint(-2, 4) for _ in range(k)) for _ in range(rng.randint(1, 10))})
            lines.append(f"tuples_in([[{','.join(xs)}]], [{','.join('[' + ','.join(map(str, t)) + ']' for t in tuples)}])")
            ts = set(tuples)
            checks.append(lambda e, xs=xs, ts=ts: tuple(e[x] for x in xs) in ts)
        elif kind in ("ad", "adst"):
            xs = rng.sample(vs, rng.randint(2, len(vs)))
            lines.append(f"{'all_different' if kind == 'ad' else 'all_distinct'}([{','.join(xs)}])")
            checks.append(lambda e, xs=xs: len({e[x] for x in xs}) == len(xs))
        elif kind == "element":
            xs = [rng.choice(vs + ["1", "3"]) for _ in range(rng.randint(1, 4))]
            i, v = rng.choice(vs), rng.choice(vs)
            lines.append(f"element({i}, [{','.join(xs)}], {v})")
            val = lambda e, x: int(x) if x.lstrip("-").isdigit() else e[x]
            checks.append(lambda e, xs=xs, i=i, v=v: 1 <= e[i] <= len(xs) and val(e, xs[e[i] - 1]) == e[v])
        elif kind == "gcc":
            xs = rng.sample(vs, rng.randint(1, len(vs)))
            keys = sorted(rng.sample(range(-2, 5), rng.randint(1, 4)))
            cnts = [rng.choice(vs + ["_", str(rng.randint(0, 2))]) for _ in keys]
            lines.append(f"global_cardinality([{','.join(xs)}], [{','.join(f'{k}-{c}' for k, c in zip(keys, cnts))}])")

            def gcc(e, xs=xs, keys=keys, cnts=cnts):
                if any(e[x] not in keys for x in xs):
                    return False
                for k, c in zip(keys, cnts):
                    n = sum(1 for x in xs if e[x] == k)
                    if c != "_" and n != (int(c) if c.lstrip("-").isdigit() else e[c]):
                        return False
                return True
            checks.append(gcc)
        elif kind == "sum":
            xs = rng.sample(vs, rng.randint(1, len(vs)))
            op = rng.choice(list(CMPS))
            t, f = expr(rng, vs)
            lines.append(f"sum([{','.join(xs)}], {op}, {t})")
            checks.append(lambda e, xs=xs, op=op, f=f: f(e) is not None and CMPS[op](sum(e[x] for x in xs), f(e)))
        elif kind == "cumulative":
            xs = [rng.choice(vs) for _ in range(rng.randint(1, 4))]
            ds = [rng.randint(0, 3) for _ in xs]
            hs = [rng.randint(0, 3) for _ in xs]
            lim = rng.randint(1, 3)
            tasks = ",".join(f"task({x},{d},_,{h},{i})" for i, (x, d, h) in enumerate(zip(xs, ds, hs)))
            lines.append(f"cumulative([{tasks}], [limit({lim})])")
            checks.append(lambda e, xs=xs, ds=ds, hs=hs, lim=lim: all(
                sum(h for x, d, h in zip(xs, ds, hs) if e[x] <= t < e[x] + d) <= lim
                for t in range(min(e[x] for x in xs), max(e[x] + d for x, d in zip(xs, ds)) + 1)))
        elif kind == "serialized":
            xs = rng.sample(vs, rng.randint(1, len(vs)))
            ds = [rng.randint(0, 3) for _ in xs]
            lines.append(f"serialized([{','.join(xs)}], [{','.join(map(str, ds))}])")
            checks.append(lambda e, xs=xs, ds=ds: all(
                e[a] + da <= e[b] or e[b] + db <= e[a]
                for i, (a, da) in enumerate(zip(xs, ds)) for (b, db) in list(zip(xs, ds))[i + 1:]))
        elif kind == "circuit":
            xs = rng.sample(vs, rng.randint(1, len(vs)))
            lines.append(f"circuit([{','.join(xs)}])")

            def circ(e, xs=xs):
                n = len(xs)
                succ = [e[x] for x in xs]
                if sorted(succ) != list(range(1, n + 1)):
                    return False
                seen, i = 0, 0
                for _ in range(n):
                    i = succ[i] - 1
                    seen += 1
                    if i == 0:
                        break
                return seen == n and i == 0
            checks.append(circ)
        elif kind == "lex":
            k = rng.randint(1, 2)
            rows = [[rng.choice(vs + ["1"]) for _ in range(k)] for _ in range(rng.randint(2, 3))]
            lines.append(f"lex_chain([{','.join('[' + ','.join(r) + ']' for r in rows)}])")
            val = lambda e, x: int(x) if x.lstrip("-").isdigit() else e[x]
            checks.append(lambda e, rows=rows: all(
                [val(e, x) for x in a] <= [val(e, x) for x in b] for a, b in zip(rows, rows[1:])))
        elif kind == "chain":
            xs = rng.sample(vs, rng.randint(1, len(vs)))
            rel = rng.choice(["#=<", "#<", "#>=", "#>", "#="])
            lines.append(f"chain([{','.join(xs)}], {rel})")
            checks.append(lambda e, xs=xs, rel=rel: all(CMPS[rel](e[a], e[b]) for a, b in zip(xs, xs[1:])))
        elif kind == "automaton":
            xs = [rng.choice(vs) for _ in range(rng.randint(1, 3))]
            states = ["a", "b", "c"][:rng.randint(1, 3)]
            arcs = sorted({(rng.choice(states), rng.randint(-1, 2), rng.choice(states)) for _ in range(rng.randint(1, 6))})
            src, snk = rng.choice(states), sorted(set(rng.sample(states, rng.randint(1, len(states)))))
            nodes = [f"source({src})"] + [f"sink({q})" for q in snk]
            lines.append(f"automaton([{','.join(xs)}], [{','.join(nodes)}], [{','.join(f'arc({a},{l},{b})' for a, l, b in arcs)}])")

            def accepts(e, xs=xs, arcs=arcs, src=src, snk=snk):
                cur = {src}
                for x in xs:
                    cur = {b for (a, l, b) in arcs if a in cur and l == e[x]}
                return bool(cur & set(snk))
            checks.append(accepts)
        else:
            xs = rng.sample(vs, rng.randint(1, len(vs)))
            cs = [rng.randint(-3, 3) for _ in xs]
            op = rng.choice(["#=", "#\\=", "#=<", "#>"])
            c = rng.randint(-5, 8)
            lines.append(f"scalar_product([{','.join(map(str, cs))}], [{','.join(xs)}], {op}, {c})")
            checks.append(lambda e, xs=xs, cs=cs, op=op, c=c: CMPS[op](sum(k * e[x] for k, x in zip(cs, xs)), c))
    for b in vs:
        if b.startswith("B"):
            lines.append(f"{b} in 0..1")

    def solutions():
        """All solutions in lexicographic order of vs (leftmost, up labeling's order)."""
        out = []
        for vals in itertools.product(*(doms[v] for v in vs)):
            e = dict(zip(vs, vals))
            if all(ch(e) for ch in checks):
                out.append(list(vals))
        return out
    return vs, lines, solutions
