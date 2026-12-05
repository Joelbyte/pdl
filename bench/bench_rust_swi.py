"""The tuple path in Rust against SWI-Prolog's tabling, on Prolog-sized problems.

    python bench/bench_rust_swi.py [--reps 3] [--only NAME ...]

pdl: a fresh Engine on the CPU per repetition, PDL_PATH=tuple (every stratum the Rust core can run
runs there; the table says how many of the program's strata did), e.run() timed - the facts loaded
before, the rules compiled inside the run. SWI-Prolog (swipl -O): the facts and rules consulted
from a file, all tables abolished, the goal timed inside Prolog (get_time/1). Best of --reps for
each. Every answer is checked: both systems give the same value (a count or a total).

Then a game's loop: a thousand steps, the state carried from step to step - pdl with the loop in Rust
(Engine.steps) and with a call a step (as Ember Vaults steps), SWI-Prolog with the state as a term,
plain Python - and pdl's fixed cost a step.

Writes bench/results_rust_swi.md.
"""
from __future__ import annotations

import argparse
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.environ["PDL_PATH"] = "tuple"
os.environ.setdefault("PDL_LLM", "off")


# ------------------------------------------------------------------ problems
def random_graph(n, m, seed, weights=None):
    rng = random.Random(seed)
    edges = set()
    while len(edges) < m:
        a, b = rng.randrange(n), rng.randrange(n)
        if a != b:
            edges.add((a, b))
    edges = sorted(edges)
    return [(a, b, rng.randint(1, weights)) for a, b in edges] if weights else edges


def layered_dag(layers, width, degree, seed):
    rng = random.Random(seed)
    node = lambda l, i: l * width + i
    return sorted({(node(l, i), node(l + 1, j)) for l in range(layers - 1) for i in range(width)
                   for j in rng.sample(range(width), degree)})


def grid(w, h, rocks, seed):
    rng = random.Random(seed)
    return [(x, y) for x in range(w) for y in range(h) if (x, y) == (0, 0) or rng.random() >= rocks]


def tree(depth):
    """par(Child, Parent) of a complete binary tree"""
    return [(c, (c - 1) // 2) for c in range(1, 2 ** (depth + 1) - 1)]


BENCHES = []


def bench(name, what, facts, pdl, value, swi, goal):
    BENCHES.append(dict(name=name, what=what, facts=facts, pdl=pdl, value=value, swi=swi, goal=goal))


g = random_graph(400, 800, 1)
bench("tc", f"transitive closure, random graph (400 nodes, {len(g)} edges)", {"e": g},
      "path(X, Y) :- e(X, Y).\npath(X, Z) :- path(X, Y), e(Y, Z).",
      lambda e: len(e.tuples("path")),
      ":- table path/2.\npath(X, Y) :- e(X, Y).\npath(X, Z) :- path(X, Y), e(Y, Z).",
      "aggregate_all(count, path(_, _), V)")

t = tree(9)
bench("sg", f"same generation, binary tree (depth 9, {len(t) + 1} nodes)", {"par": t},
      "sg(X, Y) :- par(X, P), par(Y, P), X != Y.\nsg(X, Y) :- par(X, A), sg(A, B), par(Y, B).",
      lambda e: len(e.tuples("sg")),
      ":- table sg/2.\nsg(X, Y) :- par(X, P), par(Y, P), X \\== Y.\nsg(X, Y) :- par(X, A), sg(A, B), par(Y, B).",
      "aggregate_all(count, sg(_, _), V)")

cells = grid(120, 80, 0.2, 2)
bench("grid", f"flow field: walking distance on a grid (120 x 80, {len(cells)} open cells), min", {"open": cells},
      """dist(0, 0, min(D)) :- D = 0.
dist(X2, Y, min(D)) :- dist(X, Y, D0), X2 is X + 1, open(X2, Y), D is D0 + 1.
dist(X2, Y, min(D)) :- dist(X, Y, D0), X2 is X - 1, open(X2, Y), D is D0 + 1.
dist(X, Y2, min(D)) :- dist(X, Y, D0), Y2 is Y + 1, open(X, Y2), D is D0 + 1.
dist(X, Y2, min(D)) :- dist(X, Y, D0), Y2 is Y - 1, open(X, Y2), D is D0 + 1.""",
      lambda e: sum(d for _, _, d in e.tuples("dist")),
      """:- table dist(_, _, min).
dist(0, 0, 0).
dist(X2, Y, D) :- dist(X, Y, D0), X2 is X + 1, open(X2, Y), D is D0 + 1.
dist(X2, Y, D) :- dist(X, Y, D0), X2 is X - 1, open(X2, Y), D is D0 + 1.
dist(X, Y2, D) :- dist(X, Y, D0), Y2 is Y + 1, open(X, Y2), D is D0 + 1.
dist(X, Y2, D) :- dist(X, Y, D0), Y2 is Y - 1, open(X, Y2), D is D0 + 1.""",
      "aggregate_all(sum(D), dist(_, _, D), V)")

w = random_graph(150, 600, 3, weights=20)
bench("apsp", f"all-pairs shortest paths, random weighted graph (150 nodes, {len(w)} edges), min", {"w": w},
      "sp(X, Y, min(D)) :- w(X, Y, D).\nsp(X, Z, min(D)) :- sp(X, Y, D0), w(Y, Z, W), D is D0 + W.",
      lambda e: sum(d for _, _, d in e.tuples("sp")),
      ":- table sp(_, _, min).\nsp(X, Y, D) :- w(X, Y, D).\nsp(X, Z, D) :- sp(X, Y, D0), w(Y, Z, W), D is D0 + W.",
      "aggregate_all(sum(D), sp(_, _, D), V)")

d = layered_dag(12, 60, 3, 4)
bench("count", f"all-pairs path counts, layered DAG (12 x 60, out-degree 3, {len(d)} edges), sum", {"e": d},
      "np(X, Y, sum(N)) :- e(X, Y), N = 1.\nnp(X, Z, sum(N)) :- e(X, Y), np(Y, Z, N1), N = N1.",
      lambda e: sum(n for _, _, n in e.tuples("np")),
      # (SWI's sum mode adds an answer again each time it is updated - wrong counts; the usual way:
      # a tabled count per pair over the successors)
      """:- table reach/2, cnt/3.
reach(X, Y) :- e(X, Y).
reach(X, Z) :- e(X, Y), reach(Y, Z).
cnt(X, Z, N) :- aggregate_all(sum(M), (e(X, Z), M = 1 ; e(X, Y), reach(Y, Z), cnt(Y, Z, M)), N).""",
      "aggregate_all(sum(N), (reach(X, Z), cnt(X, Z, N)), V)")

d2 = layered_dag(9, 12, 3, 5)
bench("lists", f"every path as a list, layered DAG (9 x 12, out-degree 3, {len(d2)} edges), terms", {"e": d2},
      "p(X, Y, L) :- e(X, Y), L = [Y, X].\np(X, Z, L2) :- p(X, Y, L), e(Y, Z), L2 = [Z | L].",
      lambda e: len(e.tuples("p")),
      ":- table p/3.\np(X, Y, [Y, X]) :- e(X, Y).\np(X, Z, [Z | L]) :- p(X, Y, L), e(Y, Z).",
      "aggregate_all(count, p(_, _, _), V)")

bench("fib", "Fibonacci numbers mod 1000003, up to 20000 (arithmetic, two recursive atoms)", {"top": [(20000,)]},
      """fib(0, 0).
fib(1, 1).
fib(N, F) :- fib(A, FA), B is A + 1, fib(B, FB), N is A + 2, top(T), N =< T, F is (FA + FB) mod 1000003.
answer(F) :- top(T), fib(T, F).""",
      lambda e: next(iter(e.tuples("answer")))[0],
      """:- table fib/2.
fib(0, 0).
fib(1, 1).
fib(N, F) :- N > 1, A is N - 2, B is N - 1, fib(A, FA), fib(B, FB), F is (FA + FB) mod 1000003.""",
      "top(T), fib(T, V)")


# ------------------------------------------------------------------ runs
def run_pdl(b, reps):
    from pdl import Engine
    best, value, rust, strata = None, None, 0, 0
    for _ in range(reps):
        e = Engine(b["pdl"], device="cpu")
        for p, rows in b["facts"].items():
            e.add_facts(p, rows)
        t = time.perf_counter()
        e.run()
        dt = time.perf_counter() - t
        best = dt if best is None else min(best, dt)
        value = b["value"](e)
        rec = [st for st in e.stats if not set(st.preds) <= set(b["facts"])]
        strata, rust = len(rec), sum(getattr(st, "path", "") == "tuple:rust" for st in rec)
    return best, value, rust, strata


def run_swi(b, reps, tmp):
    f = tmp / f"{b['name']}.pl"
    lines = [":- set_prolog_flag(verbose, silent).", ":- style_check(-singleton)."]
    for p, rows in b["facts"].items():
        lines += [f"{p}({', '.join(map(str, r))})." for r in rows]
    lines.append(b["swi"])
    lines.append(f"""bench :- abolish_all_tables, garbage_collect, get_time(T0), {b['goal']}, get_time(T1),
    Ms is (T1 - T0) * 1000, format("~w ~w~n", [Ms, V]).
main :- forall(between(1, {reps}, _), bench).
:- initialization(main, main).""")
    f.write_text("\n".join(lines) + "\n")
    out = subprocess.run(["swipl", "-O", "--stack-limit=8g", str(f)], capture_output=True, text=True, timeout=600)
    rows = [ln.split() for ln in out.stdout.splitlines() if ln.strip()]
    if not rows:
        raise RuntimeError(out.stderr[-2000:])
    return min(float(r[0]) for r in rows) / 1000, int(float(rows[-1][1]))


# ------------------------------------------------------------------ a game's loop
# The other benchmarks are one run each. A game is many small runs: the state (monsters, the hero,
# the score) moves on a step at a time. pdl as Ember Vaults does it: the step's rules derive the
# next state, the host carries it over (Engine.carry: rows, nothing decoded) and runs again - each
# run's strata in Rust, the loop and the carry in Python. SWI-Prolog as a Prolog game does it: a
# recursive loop carrying the state as a term (a list of monsters), foldl over it each step.
GAME_PDL = """
xmove(I, X2, Y) :- mon(I, X, Y), hero(HX, HY), abs(HX - X) >= abs(HY - Y), X2 is X + sign(HX - X), X2 != X, open(X2, Y).
xm(I) :- xmove(I, _, _).
ymove(I, X, Y2) :- mon(I, X, Y), \\+ xm(I), hero(_, HY), Y2 is Y + sign(HY - Y), Y2 != Y, open(X, Y2).
ym(I) :- ymove(I, _, _).
pos(I, X, Y) :- xmove(I, X, Y).
pos(I, X, Y) :- ymove(I, X, Y).
pos(I, X, Y) :- mon(I, X, Y), \\+ xm(I), \\+ ym(I).
hero_next(X, Y) :- tick(T), route_len(L), K is (T + 1) mod L, route(K, X, Y).
caught(I) :- pos(I, X, Y), hero_next(X, Y).
n_caught(sum(N)) :- caught(_), N = 1.
mon_next(I, X, Y) :- pos(I, X, Y), \\+ caught(I).
mon_next(I, X, Y) :- caught(I), start(I, X, Y).
score_next(S) :- score(S0), n_caught(N), S is S0 + N.
score_next(S) :- score(S), \\+ n_caught(_).
tick_next(T) :- tick(T0), T is T0 + 1.
"""
GAME_CARRY = {"mon": "mon_next", "hero": "hero_next", "score": "score_next", "tick": "tick_next"}

GAME_SWI = """
step(s(T, HX-HY, Ms, Sc), s(T1, NX-NY, Ms1, Sc1)) :-
    T1 is T + 1, route_len(L), K is T1 mod L, route(K, NX, NY),
    foldl(move(HX, HY, NX, NY), Ms, Ms1, 0, C), Sc1 is Sc + C.
move(HX, HY, NX, NY, m(I, X, Y), m(I, X2, Y2), C0, C) :-
    (   abs(HX - X) >= abs(HY - Y), X1 is X + sign(HX - X), X1 =\\= X, open(X1, Y) -> A = X1, B = Y
    ;   Y1 is Y + sign(HY - Y), Y1 =\\= Y, open(X, Y1) -> A = X, B = Y1
    ;   A = X, B = Y
    ),
    (   A =:= NX, B =:= NY -> start(I, X2, Y2), C is C0 + 1
    ;   X2 = A, Y2 = B, C = C0
    ).
loop(0, S, S) :- !.
loop(N, S0, S) :- step(S0, S1), N1 is N - 1, loop(N1, S1, S).
check(s(_, _, Ms, Sc), V) :- aggregate_all(sum(X * 1000 + Y), member(m(_, X, Y), Ms), P), V is P + Sc.
"""


def game(w, h, monsters, seed):
    """the cave (open cells), the hero's route round it (a loop), the monsters' starts"""
    rng = random.Random(seed)
    cells = [(x, y) for x in range(w) for y in range(h) if rng.random() >= 0.15]
    route = [(x, 2) for x in range(2, w - 2)] + [(w - 3, y) for y in range(3, h - 2)] + \
            [(x, h - 3) for x in range(w - 4, 1, -1)] + [(2, y) for y in range(h - 4, 2, -1)]
    opens = set(cells)
    starts = [(i, *rng.choice(cells)) for i in range(monsters)]
    return cells, route, starts, opens


def game_engine(cells, route, starts, baseline=False):
    """the game's engine, its facts given and its first run done (compiled, its strata placed)"""
    from pdl import Engine
    if baseline:
        e = Engine("tick_next(T) :- tick(T0), T is T0 + 1.", device="cpu")
        e.add_facts("tick", [(0,)])
        e.run()
        return e, {"tick": "tick_next"}
    e = Engine(GAME_PDL, device="cpu")
    e.add_facts("open", cells)
    e.add_facts("route", [(k, x, y) for k, (x, y) in enumerate(route)])
    e.add_facts("route_len", [(len(route),)])
    e.add_facts("start", starts)
    e.add_facts("mon", starts)
    e.add_facts("hero", [route[0]])
    e.add_facts("score", [(0,)])
    e.add_facts("tick", [(0,)])
    e.run()
    return e, GAME_CARRY


def game_value(e, baseline=False):
    if baseline:
        return next(iter(e.tuples("tick")))[0]
    return sum(x * 1000 + y for _, x, y in e.tuples("mon")) + next(iter(e.tuples("score")))[0]


def loop_pdl(cells, route, starts, steps, reps, baseline=False):
    """a call a step: Engine.carry, then Engine.run() (each run's strata in Rust, the loop here)"""
    best = None
    for _ in range(reps):
        e, carry = game_engine(cells, route, starts, baseline)
        run_t = carry_t = 0.0
        t0 = time.perf_counter()
        for _ in range(steps):
            t = time.perf_counter()
            e.carry(carry)
            t1 = time.perf_counter()
            e.run()
            t2 = time.perf_counter()
            carry_t += t1 - t
            run_t += t2 - t1
        total = time.perf_counter() - t0
        if best is None or total < best[0]:
            rust = sum(getattr(st, "path", "") == "tuple:rust" for st in e.stats)
            best = (total, run_t, carry_t, rust, len(e.stats))
        value = game_value(e, baseline)
    return best, value


def loop_pdl_steps(cells, route, starts, steps, reps, baseline=False):
    """the loop in Rust: Engine.steps(carry, n) - pdl evaluates every step, Rust iterates"""
    best = None
    for _ in range(reps):
        e, carry = game_engine(cells, route, starts, baseline)
        t0 = time.perf_counter()
        e.steps(carry, steps)
        total = time.perf_counter() - t0
        best = total if best is None else min(best, total)
        value = game_value(e, baseline)
    return best, value


def loop_swi(cells, route, starts, steps, reps, tmp):
    f = tmp / "loop.pl"
    lines = [":- set_prolog_flag(verbose, silent).", ":- style_check(-singleton)."]
    lines += [f"open({x}, {y})." for x, y in cells]
    lines += [f"route({k}, {x}, {y})." for k, (x, y) in enumerate(route)]
    lines += [f"route_len({len(route)}).", GAME_SWI]
    lines += [f"start({i}, {x}, {y})." for i, x, y in starts]
    ms = "[" + ", ".join(f"m({i}, {x}, {y})" for i, x, y in starts) + "]"
    hx, hy = route[0]
    lines.append(f"""bench :- garbage_collect, get_time(T0), loop({steps}, s(0, {hx}-{hy}, {ms}, 0), S), get_time(T1),
    Ms is (T1 - T0) * 1000, check(S, V), format("~w ~w~n", [Ms, V]).
main :- forall(between(1, {reps}, _), bench).
:- initialization(main, main).""")
    f.write_text("\n".join(lines) + "\n")
    out = subprocess.run(["swipl", "-O", str(f)], capture_output=True, text=True, timeout=600)
    rows = [ln.split() for ln in out.stdout.splitlines() if ln.strip()]
    if not rows:
        raise RuntimeError(out.stderr[-2000:])
    return min(float(r[0]) for r in rows) / 1000, int(float(rows[-1][1]))


def loop_python(cells, route, starts, steps, reps):
    """The same game in plain Python: the state a list of tuples, the cave a set - no pdl."""
    opens, start = set(cells), {i: (x, y) for i, x, y in starts}
    sign = lambda v: (v > 0) - (v < 0)
    best, value = None, None
    for _ in range(reps):
        t0 = time.perf_counter()
        t, (hx, hy), mons, score = 0, route[0], list(starts), 0
        for _ in range(steps):
            t += 1
            nx, ny = route[t % len(route)]
            nxt = []
            for i, x, y in mons:
                x1, y1 = x + sign(hx - x), y + sign(hy - y)
                if abs(hx - x) >= abs(hy - y) and x1 != x and (x1, y) in opens:
                    a, b = x1, y
                elif y1 != y and (x, y1) in opens:
                    a, b = x, y1
                else:
                    a, b = x, y
                if (a, b) == (nx, ny):
                    a, b = start[i]
                    score += 1
                nxt.append((i, a, b))
            mons, hx, hy = nxt, nx, ny
        dt = time.perf_counter() - t0
        best = dt if best is None else min(best, dt)
        value = sum(x * 1000 + y for _, x, y in mons) + score
    return best, value


def game_loop(reps, tmp, steps=1000):
    out = ["", f"**A game's loop: {steps} steps** (monsters chase a hero round a cave with walls; a caught "
           "one goes back to its start). pdl evaluates every step - the step's rules derive the next state, "
           "which becomes the state - two ways: `Engine.steps(carry, n)`, the loop in Rust (each step's strata "
           "there, the states moved there; nothing declared: Rust takes the loop when every stratum the carried "
           "states reach runs there), and a call a step, `Engine.carry` then `Engine.run()` from Python, as Ember "
           "Vaults steps (the strata in Rust, the loop and the carry here). SWI-Prolog: a recursive loop carrying "
           "the state as a term, `foldl` over the monster list. Python: the same game in plain Python (a list of "
           "tuples, the cave a set; no pdl). Best of "
           f"{reps}; the same final state in all four.", "",
           "| cave, monsters | pdl, loop in Rust | pdl, a call a step | SWI-Prolog | Python | pdl (Rust loop) vs SWI | vs Python | same |",
           "|---|---|---|---|---|---|---|---|"]
    rel = lambda a, b: f"{b / a:.1f}x faster" if b >= a else f"{a / b:.1f}x slower"
    for w, h, n in ((32, 20, 25), (64, 40, 400), (96, 60, 1500)):
        cells, route, starts, _ = game(w, h, n, 7)
        tr, vr = loop_pdl_steps(cells, route, starts, steps, reps)
        (tp, run_t, carry_t, rust, strata), vp = loop_pdl(cells, route, starts, steps, reps)
        ts, vs = loop_swi(cells, route, starts, steps, reps, tmp)
        tpy, vpy = loop_python(cells, route, starts, steps, reps)
        ms = lambda t: f"{t / steps * 1000:.4f} ms"
        out.append(f"| {w} x {h}, {n} | {ms(tr)} | {ms(tp)} | {ms(ts)} | {ms(tpy)} | {rel(tr, ts)} | {rel(tr, tpy)} | "
                   f"{'✓' if vr == vp == vs == vpy else f'✗ {vr} / {vp} / {vs} / {vpy}'} |")
        print(out[-1], flush=True)
    (bt, brun, bcarry, _, _), _ = loop_pdl([], [], [], steps, reps, baseline=True)
    br, _ = loop_pdl_steps([], [], [], steps, reps, baseline=True)
    out += ["", f"pdl's fixed cost a step - a program of one rule (`tick_next(T) :- tick(T0), T is T0 + 1.`): "
            f"{br / steps * 1000:.4f} ms a step with the loop in Rust; {bt / steps * 1000:.3f} ms a call a step "
            f"({brun / steps * 1000:.3f} the run, {bcarry / steps * 1000:.3f} the carry)."]
    print(out[-1], flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--loop-only", action="store_true", help="the game loop alone (printed, not written)")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="pdl-rust-swi-"))
    ver = subprocess.run(["swipl", "--version"], capture_output=True, text=True).stdout.strip()
    if a.loop_only:
        game_loop(a.reps, tmp)
        return
    rows = []
    for b in BENCHES:
        if a.only and b["name"] not in a.only:
            continue
        tp, vp, rust, strata = run_pdl(b, a.reps)
        ts, vs = run_swi(b, a.reps, tmp)
        ok = "✓" if vp == vs else f"✗ ({vs})"
        ratio = ts / tp
        rel = f"{ratio:.1f}x faster" if ratio >= 1 else f"{1 / ratio:.1f}x slower"
        rows.append(f"| {b['what']} | {vp:,} | {ok} | {rust}/{strata} | {tp * 1000:.1f} | {ts * 1000:.1f} | {rel} |")
        print(rows[-1], flush=True)
    import platform
    head = [f"pdl's tuple path in Rust vs. {ver} (tabling), {platform.machine()} {platform.system()}; "
            f"milliseconds, evaluation only, best of {a.reps} (`python bench/bench_rust_swi.py`).", "",
            "| benchmark | answer | same in SWI | strata in Rust | pdl (Rust) ms | SWI-Prolog ms | pdl vs SWI |",
            "|---|---|---|---|---|---|---|"]
    if not a.only:
        rows += game_loop(a.reps, tmp)
        (HERE / "results_rust_swi.md").write_text("\n".join(head + rows) + "\n")


if __name__ == "__main__":
    main()
