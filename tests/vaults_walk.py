"""Walking Ember Vaults' maps in tests: the levels are the dice's (levels.lp, vaults.lp "the
dungeon"), so a test asks where things are and walks there by the shortest way - never by a
fixed list of key presses."""

KEYS = {(0, -1): "arrowup", (0, 1): "arrowdown", (-1, 0): "arrowleft", (1, 0): "arrowright",
        (-1, -1): "y", (1, -1): "u", (-1, 1): "b", (1, 1): "n"}


def _ways(floor, a):
    """Breadth first from a over the floor (8 directions): {square: the square before it}."""
    prev, q = {a: None}, [a]
    for c in q:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if (dx or dy) and n in floor and n not in prev:
                    prev[n] = c
                    q.append(n)
    return prev


def step_to(floor, a, b):
    """The first step (dx, dy) of a shortest way from a to b over the floor (b may be taken)."""
    prev = _ways(set(floor) | {b}, a)
    while prev[b] != a:
        b = prev[b]
    return (b[0] - a[0], b[1] - a[1])


def key_to(floor, a, b):
    return KEYS[step_to(floor, a, b)]


def nearest(floor, a, targets):
    """Of the targets, the one the fewest steps from a (None: none reached)."""
    targets = set(map(tuple, targets))
    prev = _ways(set(floor) | targets, a)
    return min((t for t in targets if t in prev), key=lambda t: _steps(prev, t), default=None)


def _steps(prev, t):
    n = 0
    while prev[t] is not None:
        t, n = prev[t], n + 1
    return n


def where(answers):
    """The view's answers (game:hpos1/2, game:floor/2 wanted): the hero's square and the floor."""
    (h,) = answers["game:hpos1"]
    return tuple(h), {tuple(f) for f in answers["game:floor"]}


def level_one(seed, *preds):
    """The first level of a seed's game, from the rules alone (what the page does not ask for:
    portal_at, start ...): {pred: rows}."""
    from pathlib import Path
    from pdl.engine import Engine
    from pdl.program import read_files
    rules = Path(__file__).resolve().parents[1] / "examples" / "games" / "vaults" / "vaults.lp"
    e = Engine(read_files([str(rules)]).text, device="cpu", unknown="error")
    for p, n in (("hero", 7), ("depth", 1), ("act", 3), ("purchase", 3), ("cls", 1), ("ally", 5)):
        e.set_facts(p, [], arity=n)
    e.set_facts("game", [(seed,)])
    e.run()
    return {p: sorted(e.tuples(p)) for p in preds}
