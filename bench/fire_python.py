"""Fire (examples/simulation/fire/fire.lp) written again in Python, twice - with NumPy arrays and with plain
Python loops - and run beside the Datalog program on the same scene (the page's campfire: fuel
on the floor, a row of sparks, then N steps), checked to give the same state and timed per step.

    python bench/fire_python.py [--steps 60] [--size 80x60] [--loops-steps 10]

The Python versions follow the rules one for one, including what the rules leave out (a cell
without populations, a heat or smoke population too small to keep, fuel added only where there
is none), so the states can be compared population by population."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# the lattice: direction I -> (dx, dy, weight, cx, cy); w5 for heat and smoke (directions 0-4)
D9 = [(0, 0, 0.44444445, 0.0, 0.0),
      (1, 0, 0.11111111, 1.0, 0.0), (0, 1, 0.11111111, 0.0, 1.0),
      (-1, 0, 0.11111111, -1.0, 0.0), (0, -1, 0.11111111, 0.0, -1.0),
      (1, 1, 0.027777778, 1.0, 1.0), (-1, 1, 0.027777778, -1.0, 1.0),
      (-1, -1, 0.027777778, -1.0, -1.0), (1, -1, 0.027777778, 1.0, -1.0)]
W5 = [0.33333334, 0.16666667, 0.16666667, 0.16666667, 0.16666667]
OPP = [0, 3, 4, 1, 2, 7, 8, 5, 6]
OMEGA, BUOY, WIND = 1.85, 0.0025, 0.0
RELAX = {"heat": (1.8, 0.985), "smoke": (1.95, 0.996)}
IGNITION, RATE, HEAT_VALUE, SOOT = 0.15, 0.0015, 40.0, 5.0
KINDS = ["heat", "smoke"]


# ---------------------------------------------------------------- NumPy
class FireNumpy:
    """The state as arrays [direction, y, x], with a mask of which populations exist (the
    rules' state is a set of rows: a cell may have none)."""

    def __init__(self, W, H, blocks=()):
        self.W, self.H = W, H
        wall = np.zeros((H, W), bool)
        wall[0, :] = wall[H - 1, :] = True
        for x, y in blocks:
            wall[y, x] = True
        self.wall, self.air = wall, ~wall
        f32 = np.float32
        self.f = np.zeros((9, H, W), f32); self.fm = np.zeros((9, H, W), bool)
        self.g = np.zeros((2, 5, H, W), f32); self.gm = np.zeros((2, 5, H, W), bool)
        self.fuel = np.zeros((H, W), f32); self.fuelm = np.zeros((H, W), bool)
        self.w9 = np.array([d[2] for d in D9], f32)[:, None, None]
        self.cx = np.array([d[3] for d in D9], f32)[:, None, None]
        self.cy = np.array([d[4] for d in D9], f32)[:, None, None]
        # where each direction's populations land: the neighbour (x wraps), or back from a wall
        self.lands, self.bounces = [], []
        for dx, dy, *_ in D9:
            to_wall = np.roll(wall, (-dy, -dx), axis=(0, 1))   # (the cell a population moves to is a wall)
            self.bounces.append(self.air & to_wall)
            self.lands.append(self.air & ~to_wall)

    def _stream(self, post, pm, n, out, om):
        for i in range(n):
            dx, dy = D9[i][:2]
            go = pm[i] & self.lands[i]
            moved = np.roll(go, (dy, dx), axis=(0, 1))   # (never where a bounce lands: that is beside a wall)
            out[i][moved] = np.roll(post[i], (dy, dx), axis=(0, 1))[moved]
            om[i] |= moved
            b = pm[i] & self.bounces[i]
            out[OPP[i]][b] = post[i][b]
            om[OPP[i]] |= b

    def step(self, spark=(), add_fuel=(), clear=()):
        f, fm, g, gm = self.f, self.fm, self.g, self.gm
        np.seterr(divide="ignore", invalid="ignore")   # (cells without populations: masked out)
        # the flow: density and velocity, where a cell has populations of each kind
        fz = np.where(fm, f, 0)
        rho = fz.sum(0)
        right, left = fz[[1, 5, 8]].sum(0), fz[[3, 6, 7]].sum(0)
        up, down = fz[[2, 5, 6]].sum(0), fz[[4, 7, 8]].sum(0)
        has = lambda idx: fm[idx].any(0)
        uok = fm.any(0) & has([1, 5, 8]) & has([3, 6, 7]) & has([2, 5, 6]) & has([4, 7, 8])
        with np.errstate(divide="ignore", invalid="ignore"):
            ux = np.clip((right - left) / rho, -0.25, 0.25)
            uy = np.clip((up - down) / rho, -0.25, 0.25)
        # heat and smoke amounts
        gz = np.where(gm, g, 0)
        amount, am = gz.sum(1), gm.any(1)
        heat, hm = amount[0], am[0]
        # collision
        eu = self.cx * ux + self.cy * uy
        eq = self.w9 * rho * (1.0 + 3.0 * eu + 4.5 * eu * eu - 1.5 * (ux * ux + uy * uy))
        on = fm & uok
        post = np.where(on, f + OMEGA * (eq - f), 0).astype(np.float32)
        pm = on.copy()
        post += np.where(hm, 3.0 * self.w9 * self.cy * BUOY * heat, 0).astype(np.float32)
        pm |= hm
        if WIND != 0.0:
            post += np.where(fm, 3.0 * self.w9 * self.cx * WIND, 0).astype(np.float32)
            pm |= fm
        fresh = self.air & ~fm.any(0)   # (air without populations: at rest)
        post += np.where(fresh, self.w9, 0).astype(np.float32)
        pm |= fresh
        # combustion: sources of heat and smoke, the fuel left
        burning = self.fuelm & hm & (heat > IGNITION)
        burn = np.where(burning, np.minimum(self.fuel, RATE), 0)
        src = np.zeros((2, self.H, self.W), np.float32)
        srcm = np.zeros((2, self.H, self.W), bool)
        src[0] += burn * HEAT_VALUE; src[1] += burn * SOOT
        srcm[0] |= burning; srcm[1] |= burning
        for x, y, e in spark:
            if self.air[y, x]:
                src[0, y, x] += e; srcm[0, y, x] = True
        # heat and smoke: collision, sources, the tiny populations dropped, streaming
        gpost = np.zeros_like(g); gpm = np.zeros_like(gm)
        u5x, u5y = self.cx[:5], self.cy[:5]
        w5 = np.array(W5, np.float32)[:, None, None]
        for k, kind in enumerate(KINDS):
            om_, keep = RELAX[kind]
            gpost[k] = np.where(gm[k], keep * (1.0 - om_) * g[k], 0)
            gpm[k] = gm[k].copy()
            ok = am[k] & uok
            gpost[k] += np.where(ok, keep * om_ * w5 * amount[k] * (1.0 + 3.0 * (u5x * ux + u5y * uy)), 0)
            gpm[k] |= ok
            gpost[k] += np.where(srcm[k], w5 * src[k], 0)
            gpm[k] |= srcm[k]
        gpm &= np.abs(gpost) > 0.00001
        f1, f1m = np.zeros_like(f), np.zeros_like(fm)
        self._stream(post, pm, 9, f1, f1m)
        g1, g1m = np.zeros_like(g), np.zeros_like(gm)
        for k in range(2):
            self._stream(gpost[k], gpm[k], 5, g1[k], g1m[k])
        clr = np.zeros((self.H, self.W), bool)
        for x, y in clear:
            clr[y, x] = True
        q2 = self.fuel - burn
        fuel1m = (burning & (q2 > 0.001) & ~clr) | (self.fuelm & ~burning & self.air & ~clr)
        fuel1 = np.where(burning, q2, self.fuel)
        for x, y, q in add_fuel:
            if self.air[y, x] and not self.fuelm[y, x]:
                fuel1[y, x], fuel1m[y, x] = q, True
        self.f, self.fm, self.g, self.gm = f1, f1m, g1, g1m
        self.fuel, self.fuelm = np.where(fuel1m, fuel1, 0).astype(np.float32), fuel1m


# ---------------------------------------------------------------- plain Python
class FireLoops:
    """The state as dicts of rows, as the rules hold it: f[(x, y, i)], g[(kind, x, y, i)],
    fuel[(x, y)] - each rule a loop over its rows."""

    def __init__(self, W, H, blocks=()):
        self.W, self.H = W, H
        self.wall = {(x, 0) for x in range(W)} | {(x, H - 1) for x in range(W)} | set(blocks)
        self.air = {(x, y) for x in range(W) for y in range(H) if (x, y) not in self.wall}
        self.link = {}
        for (x, y) in self.air:
            for i, (dx, dy, *_) in enumerate(D9):
                x2, y2 = (x + dx) % W, y + dy
                self.link[(x, y, i)] = (x2, y2, i) if (x2, y2) in self.air else (x, y, OPP[i])
        self.f, self.g, self.fuel = {}, {}, {}

    def step(self, spark=(), add_fuel=(), clear=()):
        cells = {}
        for (x, y, i), v in self.f.items():
            cells.setdefault((x, y), {})[i] = v
        u = {}
        for c, pops in cells.items():
            if not all(any(i in pops for i in grp) for grp in ([1, 5, 8], [3, 6, 7], [2, 5, 6], [4, 7, 8])):
                continue
            r = sum(pops.values())
            ux = max(-0.25, min(0.25, (sum(pops.get(i, 0.0) for i in (1, 5, 8)) - sum(pops.get(i, 0.0) for i in (3, 6, 7))) / r))
            uy = max(-0.25, min(0.25, (sum(pops.get(i, 0.0) for i in (2, 5, 6)) - sum(pops.get(i, 0.0) for i in (4, 7, 8))) / r))
            u[c] = (r, ux, uy)
        amount = {}
        for (k, x, y, i), v in self.g.items():
            amount[(k, x, y)] = amount.get((k, x, y), 0.0) + v
        post = {}
        for (x, y, i), fv in self.f.items():
            if (x, y) in u:
                r, ux, uy = u[(x, y)]
                _, _, w, cx, cy = D9[i]
                eu = cx * ux + cy * uy
                post[(x, y, i)] = post.get((x, y, i), 0.0) + fv + OMEGA * (w * r * (1.0 + 3.0 * eu + 4.5 * eu * eu - 1.5 * (ux * ux + uy * uy)) - fv)
        for (k, x, y), t in amount.items():
            if k == "heat":
                for i, (_, _, w, _, cy) in enumerate(D9):
                    post[(x, y, i)] = post.get((x, y, i), 0.0) + 3.0 * w * cy * BUOY * t
        for c in self.air:
            if c not in cells:
                for i, (_, _, w, _, _) in enumerate(D9):
                    post[c + (i,)] = post.get(c + (i,), 0.0) + w
        burn = {}
        for c, q in self.fuel.items():
            t = amount.get(("heat",) + c)
            if t is not None and t > IGNITION:
                burn[c] = min(q, RATE)
        source = {}
        for c, b in burn.items():
            source.setdefault(("heat",) + c, []).append(b * HEAT_VALUE)
            source.setdefault(("smoke",) + c, []).append(b * SOOT)
        for x, y, e in spark:
            if (x, y) in self.air:
                source.setdefault(("heat", x, y), []).append(e)
        gpost = {}
        for (k, x, y, i), v in self.g.items():
            om, keep = RELAX[k]
            gpost[(k, x, y, i)] = gpost.get((k, x, y, i), 0.0) + keep * (1.0 - om) * v
        for (k, x, y), a in amount.items():
            if (x, y) in u:
                _, ux, uy = u[(x, y)]
                om, keep = RELAX[k]
                for i in range(5):
                    _, _, _, cx, cy = D9[i]
                    gpost[(k, x, y, i)] = gpost.get((k, x, y, i), 0.0) + keep * om * W5[i] * a * (1.0 + 3.0 * (cx * ux + cy * uy))
        for key, es in source.items():
            for e in es:
                for i in range(5):
                    gpost[key + (i,)] = gpost.get(key + (i,), 0.0) + W5[i] * e
        f1 = {}
        for (x, y, i), p in post.items():
            to = self.link.get((x, y, i))
            if to is not None:
                f1[to] = p
        g1 = {}
        for (k, x, y, i), p in gpost.items():
            if abs(p) > 0.00001:
                to = self.link.get((x, y, i))
                if to is not None:
                    g1[(k,) + to] = p
        clr = set(clear)
        fuel1 = {}
        for c, q in self.fuel.items():
            if c in clr:
                continue
            if c in burn:
                if q - burn[c] > 0.001:
                    fuel1[c] = q - burn[c]
            elif c in self.air:
                fuel1[c] = q
        for x, y, q in add_fuel:
            if (x, y) in self.air and (x, y) not in self.fuel:
                fuel1[(x, y)] = q
        self.f, self.g, self.fuel = f1, g1, fuel1


# ---------------------------------------------------------------- the Datalog program
class FireDatalog:
    """fire.lp in the engine: facts in, run, carry the next state in (as the page does)."""

    CARRY = {"f": "f1", "g": "g1", "fuel": "fuel1"}

    def __init__(self, W, H, blocks=(), device="cpu"):
        from pdl.engine import Engine
        src = (ROOT / "examples" / "simulation" / "fire" / "fire.lp").read_text().replace("size(80, 60).", f"size({W}, {H}).")
        self.e = e = Engine(src, device=device)
        for p, a in [("f", 4), ("g", 5), ("fuel", 3), ("block", 2), ("spark", 3), ("add_fuel", 3), ("clear", 2), ("puff", 3)]:
            e.set_facts(p, [], arity=a)
        e.set_facts("block", list(blocks), arity=2)

    def step(self, spark=(), add_fuel=(), clear=()):
        e = self.e
        for p, rows in (("spark", spark), ("add_fuel", add_fuel), ("clear", clear)):
            e.set_facts(p, list(rows), arity=e.arity[p])   # (the same facts again: nothing changes)
        e.run()
        e.carry(self.CARRY)

    def state(self):
        """(f, g, fuel) as dicts, as FireLoops holds them."""
        e = self.e
        e.run()   # (the carried state is facts until a run reads them: this one carries nothing)
        x, y, i, v = e.columns("f")
        f = {(int(a), int(b), int(c)): float(d) for a, b, c, d in zip(x, y, i, v)}
        g = {(KINDS[int(k)], int(a), int(b), int(c)): float(d) for k, a, b, c, d in zip(*e.columns("g"))}   # (kinds numbered)
        fuel = {(int(a), int(b)): float(q) for a, b, q in zip(*e.columns("fuel"))}
        return f, g, fuel


def numpy_state(s: FireNumpy):
    f = {(int(x), int(y), int(i)): float(s.f[i, y, x]) for i, y, x in zip(*np.nonzero(s.fm))}
    g = {(KINDS[k], int(x), int(y), int(i)): float(s.g[k, i, y, x]) for k, i, y, x in zip(*np.nonzero(s.gm))}
    fuel = {(int(x), int(y)): float(s.fuel[y, x]) for y, x in zip(*np.nonzero(s.fuelm))}
    return f, g, fuel


def compare(a, b):
    """Largest difference between two states (and rows in one but not the other)."""
    out = []
    for name, x, y in zip(("f", "g", "fuel"), a, b):
        only = len(x.keys() ^ y.keys())
        both = x.keys() & y.keys()
        d = max((abs(x[k] - y[k]) for k in both), default=0.0)
        out.append(f"{name}: {len(x)}/{len(y)} rows, {only} in one only, max diff {d:.2e}")
    return "; ".join(out)


def campfire(W):
    c = W // 2
    fuel = [(x, y, 1.0) for y in range(1, 7) for x in range(c - 9 + y, c + 9 - y + 1)]
    spark = [(x, 1, 0.8) for x in range(c - 6, c + 7)]
    return fuel, spark


def timed(sim, steps, first):
    sim.step(**first)
    t = time.perf_counter()
    for _ in range(steps):
        sim.step()
    return (time.perf_counter() - t) * 1000 / steps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--loops-steps", type=int, default=10)
    ap.add_argument("--size", default="80x60")
    a = ap.parse_args()
    W, H = (int(v) for v in a.size.split("x"))
    fuel, spark = campfire(W)
    first = {"add_fuel": fuel, "spark": spark}

    # the same states? (a few steps: the plain loops are slow)
    n = a.loops_steps
    sims = {"datalog": FireDatalog(W, H), "numpy": FireNumpy(W, H), "loops": FireLoops(W, H)}
    for s in sims.values():
        s.step(**first)
        for _ in range(n):
            s.step()
    dl = sims["datalog"].state()
    print(f"after {n + 1} steps, {W}x{H}:")
    print("  numpy vs datalog:", compare(numpy_state(sims["numpy"]), dl))
    l = sims["loops"]
    print("  loops vs datalog:", compare((l.f, l.g, l.fuel), dl))

    # time per step, the fire burning (after the first step; each warmed up first)
    print(f"time per step ({W}x{H}, {9 * W * (H - 2)} flow populations):")
    for name, mk, steps in (("datalog (pdl engine, cpu)", lambda: FireDatalog(W, H), a.steps),
                            ("numpy", lambda: FireNumpy(W, H), a.steps),
                            ("plain python", lambda: FireLoops(W, H), max(3, n))):
        timed(mk(), 3, first)   # (warm-up)
        ms = timed(mk(), steps, first)
        print(f"  {name:28s} {ms:8.2f} ms")


if __name__ == "__main__":
    main()
