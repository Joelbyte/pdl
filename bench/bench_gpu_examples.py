"""The large examples of examples/gpu (problems usually solved with GPU assistance), each
against a hand-written PyTorch version (what one writes to use a GPU without pdl, on the CPU
and on MPS) and a plain reference that every answer is checked against:

  cube        pocket_cube.lp: BFS over all 3,674,160 positions of the 2x2x2 cube
              (PyTorch: level-synchronous BFS on packed states, sort-based dedup)
  flow        flow_field.lp: distance field + flow field of an RTS map
              (PyTorch: wavefront relaxation of the whole grid until stable, as compute
              shaders do it; reference: Dijkstra with heapq)
  align       alignment.lp: batched Smith-Waterman, the best local score of every pair
              (PyTorch: anti-diagonal sweep, all pairs at once; reference: Python DP)
  graph       graph500.lp's kernels on its R-MAT graph: BFS, SSSP, connected components,
              triangles (PyTorch: frontier BFS / Bellman-Ford with scatter-min, label
              propagation, oriented wedge checks; reference: networkx)

    python bench/bench_gpu_examples.py [--only cube flow] [--timeout 60]

Writes bench/results_gpu_examples.md. Every case runs in its own process with a timeout.
"""
from __future__ import annotations

import argparse
import heapq
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
EX = ROOT / "examples" / "gpu"

SIZES = {"cube": [None], "flow": [512, 1024], "align": [100, 300], "graph": [14, 16],
         "life": [256, 1024], "chomp": [8, 10], "kmeans": [20000, 125000]}
LIFE_GENS = {256: 100, 1024: 50}
SYSTEMS = [("pdl", "cpu"), ("pdl", "mps"), ("PyTorch by hand", "cpu"), ("PyTorch by hand", "mps"),
           ("reference", "cpu")]


def _sync(dev):
    import torch
    if dev == "mps":
        torch.mps.synchronize()


def _timed(f, dev, warm):
    """(result, seconds of the last run): MPS runs twice (the second without compilation)."""
    out, t = None, 0.0
    for _ in range(2 if warm and dev != "cpu" else 1):
        t0 = time.perf_counter()
        out = f()
        _sync(dev)
        t = time.perf_counter() - t0
    return out, t


def _pdl(text, dev, answer):
    from pdl import Engine

    def go():
        e = Engine(text, device=dev)
        e.run()
        return e
    times = []
    for _ in range(2 if dev != "cpu" else 1):
        e = Engine(text, device=dev)
        t = time.perf_counter()
        e.run()
        times.append(time.perf_counter() - t)
    return answer(e), times[-1]


# ----------------------------------------------------------------------------- the cube
CUBE_TURNS = None


def cube_turns():
    """(sources, twists) of the 9 moves, from pocket_cube.pl's turn/4 facts."""
    text = (EX / "pocket_cube" / "pocket_cube.pl").read_text()
    out = []
    for k, f, src, tw in re.findall(r"^turn\((\d), (\w), \[([\d, ]+)\], \[([\d, ]+)\]\)\.", text, re.M):
        out.append(([int(x) for x in src.split(",")], [int(x) for x in tw.split(",")]))
    return out


SOLVED = [0, 3, 6, 9, 12, 15, 18]


def cube_pdl(dev, _):
    text = (EX / "pocket_cube" / "pocket_cube.lp").read_text()
    text = text[:text.index("% each position as one integer")]   # (code/2 is for pocket_cube.pl)
    return _pdl(text, dev, lambda e: sorted(e.tuples("depth")))


def cube_torch(dev, _):
    import torch
    turns = cube_turns()
    W = 5

    def pack(c):
        k = c[:, 0].clone()
        for j in range(1, 7):
            k |= c[:, j] << (W * j)
        return k

    def unpack(k):
        return torch.stack([(k >> (W * j)) & 31 for j in range(7)], 1)

    src = torch.tensor([s for s, _ in turns], device=dev)
    tw = torch.tensor([t for _, t in turns], device=dev)

    def run():
        start = pack(torch.tensor([SOLVED], device=dev))
        seen, frontier, depth = start, start, [(0, 1)]
        d = 0
        while len(frontier):
            c = unpack(frontier)                                   # [n, 7]
            moved = c[:, src]                                      # [n, 9, 7]
            t = tw.unsqueeze(0)
            moved = moved - moved % 3 + (moved + t) % 3
            nxt = torch.unique(pack(moved.reshape(-1, 7)))
            pos = torch.searchsorted(seen, nxt).clamp_(max=len(seen) - 1)
            nxt = nxt[seen[pos] != nxt]
            if not len(nxt):
                break
            d += 1
            depth.append((d, len(nxt)))
            seen = torch.sort(torch.cat([seen, nxt])).values
            frontier = nxt
        return depth
    return _timed(run, dev, True)


def cube_reference(_, __):
    """Known: the distribution of the 2x2x2 cube's half-turn distances."""
    return ([(0, 1), (1, 9), (2, 54), (3, 321), (4, 1847), (5, 9992), (6, 50136), (7, 227536), (8, 870072),
             (9, 1887748), (10, 623800), (11, 2644)], 0.0)


# ----------------------------------------------------------------------------- the flow field
def flow_text(side):
    src = (EX.parent / "simulation" / "flow_field" / "flow_field.lp").read_text()
    scale = side / 256
    text = re.sub(r"side\(\d+\)\.", f"side({side}).", src)
    text = re.sub(r"lake\((\d+), (\d+), (\d+)\)",
                  lambda m: "lake(%d, %d, %d)" % tuple(int(int(g) * scale) for g in m.groups()), text)
    return re.sub(r"goal\((\d+), (\d+)\)",
                  lambda m: "goal(%d, %d)" % tuple(int(int(g) * scale) for g in m.groups()), text)


def flow_map(side):
    """The map of flow_field.lp, in numpy: cost per cell (0: water), the goal."""
    import numpy as np
    text = flow_text(side)
    lakes = [tuple(map(int, m)) for m in re.findall(r"lake\((\d+), (\d+), (\d+)\)", text)]
    gx, gy = map(int, re.search(r"goal\((\d+), (\d+)\)", text).groups())
    X, Y = np.meshgrid(np.arange(side), np.arange(side), indexing="ij")
    water = np.zeros((side, side), bool)
    for cx, cy, r in lakes:
        water |= (X - cx) ** 2 + (Y - cy) ** 2 < r * r
    forest = ((X // 16) * 7919 + (Y // 16) * 104729) % 5 == 0
    cost = np.where(water, 0, np.where(forest, 3, 1))
    return cost, (gx, gy)


def flow_answer(D):
    """(reachable cells, farthest distance, sum of distances)"""
    return D


def flow_pdl(dev, side):
    def ans(e):
        d = e.tuples("dist")
        return (len(d), max(v for *_, v in d), sum(v for *_, v in d))
    return _pdl(flow_text(side), dev, ans)


def flow_torch(dev, side):
    import numpy as np
    import torch
    cost_np, (gx, gy) = flow_map(side)

    def run():
        cost = torch.tensor(cost_np, device=dev)
        inf = 1 << 40
        ok = cost > 0
        D = torch.full((side, side), inf, dtype=torch.int64, device=dev)
        D[gx, gy] = 0
        while True:   # relax the whole grid until nothing changes (checked every 16 passes)
            before = D
            for _ in range(16):
                best = D.clone()
                best[1:, :] = torch.minimum(best[1:, :], D[:-1, :])
                best[:-1, :] = torch.minimum(best[:-1, :], D[1:, :])
                best[:, 1:] = torch.minimum(best[:, 1:], D[:, :-1])
                best[:, :-1] = torch.minimum(best[:, :-1], D[:, 1:])
                new = torch.where(ok & (best < inf), best + cost, inf)
                new[gx, gy] = 0
                D = torch.minimum(D, new)
            if bool((D == before).all()):
                break
        reach = D < inf
        return int(reach.sum()), int(D[reach].max()), int(D[reach].sum())
    return _timed(run, dev, True)


def flow_reference(_, side):
    cost, (gx, gy) = flow_map(side)
    t = time.perf_counter()
    dist = {(gx, gy): 0}
    heap = [(0, gx, gy)]
    while heap:
        d, x, y = heapq.heappop(heap)
        if dist.get((x, y)) != d:
            continue
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < side and 0 <= ny < side and cost[nx, ny]:
                nd = d + int(cost[nx, ny])
                if nd < dist.get((nx, ny), 1 << 62):
                    dist[nx, ny] = nd
                    heapq.heappush(heap, (nd, nx, ny))
    return (len(dist), max(dist.values()), sum(dist.values())), time.perf_counter() - t


# ----------------------------------------------------------------------------- alignment
def align_text(pairs):
    return re.sub(r"pairs\(\d+\)\.", f"pairs({pairs}).", (EX / "alignment" / "alignment.lp").read_text())


def align_seqs(pairs):
    """The reads and windows of alignment.lp, in Python."""
    def h(x, m):
        q = (x * m + 12345) % 1000003
        return q * q % 1000003 // 7 % 4
    wins = [[h(s * 1000 + j, 40503) for j in range(120)] for s in range(pairs)]
    reads = []
    for s in range(pairs):
        if s % 2 == 0:
            off = s % 17
            r = []
            for i in range(100):
                c0 = wins[s][i + off]
                m = (s * 1000 + i) * 40503 % 65521 // 64 % 10
                r.append(c0 if m != 0 else (c0 + 1) % 4)
            reads.append(r)
        else:
            reads.append([h(s * 1000 + i, 30011) for i in range(100)])
    return reads, wins


def align_pdl(dev, pairs):
    return _pdl(align_text(pairs), dev, lambda e: sorted(e.tuples("score")))


def align_torch(dev, pairs):
    import torch
    reads, wins = align_seqs(pairs)

    def run():
        A = torch.tensor(reads, device=dev)            # [P, 100]
        B = torch.tensor(wins, device=dev)             # [P, 120]
        P, n, m = A.shape[0], A.shape[1], B.shape[1]
        H = torch.zeros(P, n + 1, m + 1, dtype=torch.int32, device=dev)
        for d in range(2, n + m + 1):                  # anti-diagonal i + j = d
            i = torch.arange(max(1, d - m), min(n, d - 1) + 1, device=dev)
            j = d - i
            s = torch.where(A[:, i - 1] == B[:, j - 1], 2, -1).to(torch.int32)
            v = torch.maximum(H[:, i - 1, j - 1] + s, torch.maximum(H[:, i - 1, j], H[:, i, j - 1]) - 2)
            H[:, i, j] = torch.clamp(v, min=0)
        best = H.amax(dim=(1, 2)).tolist()
        return [(s, b) for s, b in enumerate(best) if b > 0]
    return _timed(run, dev, True)


def align_reference(_, pairs):
    reads, wins = align_seqs(pairs)
    t = time.perf_counter()
    out = []
    for s, (a, b) in enumerate(zip(reads, wins)):
        best, prev = 0, [0] * (len(b) + 1)
        for i in range(1, len(a) + 1):
            cur = [0] * (len(b) + 1)
            for j in range(1, len(b) + 1):
                v = max(0, prev[j - 1] + (2 if a[i - 1] == b[j - 1] else -1), prev[j] - 2, cur[j - 1] - 2)
                cur[j] = v
                best = max(best, v)
            prev = cur
        if best:
            out.append((s, best))
    return out, time.perf_counter() - t


# ----------------------------------------------------------------------------- graph kernels
def graph_edges(scale):
    """graph500.lp's R-MAT edges (the same generator, in Python): sorted undirected pairs."""
    import numpy as np
    P = 2147483647
    k = np.arange(16 * (1 << scale), dtype=np.int64)
    h = (k * 16807 + 12345) % P
    u = np.zeros_like(k)
    v = np.zeros_like(k)
    for _ in range(scale):
        h = h * 48271 % P
        p = h * 100 // P
        bu = (p >= 76).astype(np.int64)
        bv = (((p >= 57) & (p < 76)) | (p >= 95)).astype(np.int64)
        u, v = 2 * u + bu, 2 * v + bv
    keep = u != v
    e = np.unique(np.concatenate([np.stack([u[keep], v[keep]], 1), np.stack([v[keep], u[keep]], 1)]), axis=0)
    return e


def graph_kernels_text():
    return (EX / "graph500" / "graph500.lp").read_text().split("% ---------------------------------------------------------------- the kernels (from e/2)")[1]


def graph_pdl(dev, scale):
    from pdl import Engine
    e2 = graph_edges(scale)
    rows = [tuple(map(int, r)) for r in e2]
    times, e = [], None
    for _ in range(2 if dev != "cpu" else 1):
        e = Engine(graph_kernels_text(), device=dev)
        e.add_facts("e", rows)
        t = time.perf_counter()
        e.run()
        times.append(time.perf_counter() - t)
    one = lambda p: next(iter(e.tuples(p)))[0]
    return (one("reached"), one("depth"), one("components"), one("farthest"), one("triangles")), times[-1]


def graph_torch(dev, scale):
    import numpy as np
    import torch
    e2 = graph_edges(scale)

    def run():
        E = torch.tensor(e2, device=dev)
        u, v = E[:, 0], E[:, 1]
        n = int(E.max()) + 1
        deg = torch.bincount(u, minlength=n)
        root = int(torch.argmax(deg))   # (ties: the smallest id, as root/1)
        # BFS, frontier by frontier
        dist = torch.full((n,), -1, dtype=torch.int64, device=dev)
        dist[root] = 0
        front = torch.zeros(n, dtype=torch.bool, device=dev)
        front[root] = True
        d = 0
        while True:
            hit = torch.zeros(n, dtype=torch.bool, device=dev)
            hit[v[front[u]]] = True
            new = hit & (dist < 0)
            if not bool(new.any()):
                break
            d += 1
            dist[new] = d
            front = new
        reached, depth = int((dist >= 0).sum()), d
        # SSSP: Bellman-Ford from the changed vertices, scatter-min
        w = (torch.minimum(u, v) * 7919 + torch.maximum(u, v) * 104729) % 10 + 1
        inf = 1 << 40
        sd = torch.full((n,), inf, dtype=torch.int64, device=dev)
        sd[root] = 0
        changed = torch.zeros(n, dtype=torch.bool, device=dev)
        changed[root] = True
        while bool(changed.any()):
            sel = changed[u]
            cand = torch.full((n,), inf, dtype=torch.int64, device=dev)
            cand.scatter_reduce_(0, v[sel], sd[u[sel]] + w[sel], reduce="amin")
            changed = cand < sd
            sd = torch.minimum(sd, cand)
        farthest = int(sd[sd < inf].max())
        # connected components: label propagation to the minimum
        has = deg > 0
        lab = torch.arange(n, device=dev)
        while True:
            new = lab.clone().scatter_reduce_(0, v, lab[u], reduce="amin")
            if bool((new == lab).all()):
                break
            lab = new
        comps = int(((lab == torch.arange(n, device=dev)) & has).sum())
        # triangles: orient by (degree, id), then check each wedge's closing edge
        up = (deg[u] < deg[v]) | ((deg[u] == deg[v]) & (u < v))
        ou, ov = u[up], v[up]
        key = ou * n + ov
        keys = torch.sort(key).values
        order = torch.argsort(ou, stable=True)
        ou, ov = ou[order], ov[order]
        start = torch.zeros(n + 1, dtype=torch.int64, device=dev)
        start[1:] = torch.cumsum(torch.bincount(ou, minlength=n), 0)
        tri = 0
        cnt = (start[1:] - start[:-1])[ou]          # per oriented edge a->b: out-degree of a
        chunk = 1 << 22
        idx = torch.arange(len(ou), device=dev)
        rep = torch.repeat_interleave(idx, cnt)     # wedge (a->b, a->c): edge index of a->b
        base = start[ou[rep]]
        offs = torch.arange(len(rep), device=dev) - torch.repeat_interleave(torch.cumsum(cnt, 0) - cnt, cnt)
        for s in range(0, len(rep), chunk):
            b = ov[rep[s:s + chunk]]
            c = ov[base[s:s + chunk] + offs[s:s + chunk]]
            q = b * n + c
            pos = torch.searchsorted(keys, q).clamp_(max=len(keys) - 1)
            tri += int((keys[pos] == q).sum())
        return reached, depth, comps, farthest, tri
    return _timed(run, dev, True)


def graph_reference(_, scale):
    import networkx as nx
    e2 = graph_edges(scale)
    G = nx.Graph()
    G.add_edges_from(map(tuple, e2.tolist()))
    t = time.perf_counter()
    deg = dict(G.degree())
    top = max(deg.values())
    root = min(v for v, d in deg.items() if d == top)
    lv = nx.single_source_shortest_path_length(G, root)
    for a, b in G.edges():
        G[a][b]["w"] = (min(a, b) * 7919 + max(a, b) * 104729) % 10 + 1
    sp = nx.single_source_dijkstra_path_length(G, root, weight="w")
    out = (len(lv), max(lv.values()), nx.number_connected_components(G), max(sp.values()),
           sum(nx.triangles(G).values()) // 3)
    return out, time.perf_counter() - t


# ----------------------------------------------------------------------------- stages: Life, Chomp
def life_text(side):
    text = (EX.parent / "simulation" / "life" / "life.lp").read_text()
    text = re.sub(r"side\(\d+\)\.", f"side({side}).", text)
    return re.sub(r"gens\(\d+\)\.", f"gens({LIFE_GENS[side]}).", text)


def life_board(side):
    import numpy as np
    X, Y = np.meshgrid(np.arange(1, side + 1), np.arange(1, side + 1), indexing="ij")
    q = ((X * 1000 + Y) * 40503 + 12345) % 1000003
    B = np.zeros((side + 2, side + 2), np.int64)
    B[1:-1, 1:-1] = q * q % 1000003 % 3 == 0
    return B


def life_pdl(dev, side):
    def ans(e):
        pop = dict(e.tuples("population"))
        return [pop.get(g, 0) for g in range(LIFE_GENS[side] + 1)]
    return _pdl(life_text(side), dev, ans)


def life_torch(dev, side):
    import torch
    B0 = life_board(side)

    def run():
        B = torch.tensor(B0, device=dev)
        pops = [int(B.sum())]
        for _ in range(LIFE_GENS[side]):   # (a stencil: the 8 shifted boards summed)
            n = sum(torch.roll(B, (dx, dy), (0, 1)) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) - B
            B = ((n == 3) | ((B == 1) & (n == 2))).long()
            B[0, :] = B[-1, :] = B[:, 0] = B[:, -1] = 0
            pops.append(B.sum())
        return [int(x) for x in torch.stack([torch.as_tensor(p, device=dev) for p in pops]).tolist()]
    return _timed(run, dev, True)


def life_reference(_, side):
    import numpy as np
    B = life_board(side)
    t = time.perf_counter()
    pops = [int(B.sum())]
    for _ in range(LIFE_GENS[side]):
        n = sum(np.roll(np.roll(B, dx, 0), dy, 1) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) - B
        B = ((n == 3) | ((B == 1) & (n == 2))).astype(np.int64)
        B[0, :] = B[-1, :] = B[:, 0] = B[:, -1] = 0
        pops.append(int(B.sum()))
    return pops, time.perf_counter() - t


def chomp_text(n):
    """chomp.lp for an n x n board (its generated move rules, made again)."""
    text = (EX / "chomp" / "chomp.lp").read_text()
    if n == 10:
        return text
    sys.path.insert(0, str(ROOT / "tests"))
    from test_stages import chomp_program
    return chomp_program(n, n) + text[text.index("% the first moves"):].split("% ?-")[0].replace(
        text[text.index("first(0"):text.index("winning(C, R)")], "") + "\n"


def chomp_pdl(dev, n):
    def ans(e):
        won = len(e.tuples("won"))
        lost = len(e.tuples("lost"))
        start = sum(n * 16 ** j for j in range(n))
        return (won, lost, next(t for t, s in e.tuples("won") if s == start))
    return _pdl(chomp_text(n), dev, ans)


def chomp_torch(dev, n):
    return None, None   # (a hand-written GPU retrograde solver: a project of its own)


def chomp_reference(_, n):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_stages import chomp_reference as ref
    t = time.perf_counter()
    r = ref(n, n)
    start = sum(n * 16 ** j for j in range(n))
    won = sum(1 for w, _ in r.values() if w)
    return (won, len(r) - won, r[start][1]), time.perf_counter() - t


# ----------------------------------------------------------------------------- k-means
KM_BLOBS = [(60, 60), (190, 50), (125, 120), (50, 185), (200, 190), (120, 210), (215, 120), (45, 120)]


def kmeans_text(n):
    return re.sub(r"n\(\d+\)\.", f"n({n}).", (EX / "kmeans" / "kmeans.lp").read_text())


def kmeans_points(n):
    import numpy as np
    P, X, Y, B = [], [], [], []
    for b, (bx, by) in enumerate(KM_BLOBS):
        p = b * 1000000 + np.arange(n, dtype=np.int64)
        h = (p * 40503 + 12345) % 1000003
        h2, g = h * h % 1000003, (p * 69069 + 777) % 999983
        h3, g2 = h2 * h % 1000003, g * g % 999983
        g3 = g2 * g % 999983
        P.append(p), B.append(np.full(n, b))
        X.append(bx + h % 23 + h2 % 23 + h3 % 23 - 33), Y.append(by + g % 23 + g2 % 23 + g3 % 23 - 33)
    return map(np.concatenate, (P, X, Y, B))


def kmeans_answer(cx, cy, a, B):
    import numpy as np
    correct = sum(int(np.bincount(B[a == c], minlength=8).max()) for c in range(8))
    return sorted(zip(range(8), [int(x) for x in cx], [int(y) for y in cy])), correct


def kmeans_pdl(dev, n):
    return _pdl(kmeans_text(n), dev, lambda e: (sorted(e.tuples("final")), next(iter(e.tuples("correct")))[0]))


def kmeans_torch(dev, n):
    """Lloyd's algorithm by hand: farthest-point seeding, then distance matrix, argmin, means."""
    import torch
    P0, X0, Y0, B = kmeans_points(n)

    def run():
        P, X, Y = (torch.tensor(v, device=dev) for v in (P0, X0, Y0))
        seeds = [int((P == 17).nonzero()[0])]
        dmin = torch.full_like(X, 1 << 40)
        for _ in range(7):
            s = seeds[-1]
            dmin = torch.minimum(dmin, (X - X[s]) ** 2 + (Y - Y[s]) ** 2)
            seeds.append(int(torch.argmax(dmin * 10000000 + P)))
        cx, cy = X[seeds].clone(), Y[seeds].clone()
        ks = torch.arange(8, device=dev)
        while True:
            q = (((X[:, None] - cx) ** 2 + (Y[:, None] - cy) ** 2) * 16 + ks).min(1).values
            a = q % 16
            cnt = torch.zeros(8, dtype=torch.int64, device=dev).index_add_(0, a, torch.ones_like(a))
            nx = torch.zeros(8, dtype=torch.int64, device=dev).index_add_(0, a, X) // cnt
            ny = torch.zeros(8, dtype=torch.int64, device=dev).index_add_(0, a, Y) // cnt
            if bool((nx == cx).all() and (ny == cy).all()):
                break
            cx, cy = nx, ny
        return cx.cpu().numpy(), cy.cpu().numpy(), a.cpu().numpy()
    (cx, cy, a), t = _timed(run, dev, True)
    return kmeans_answer(cx, cy, a, B), t


def kmeans_reference(_, n):
    import numpy as np
    P, X, Y, B = kmeans_points(n)
    t = time.perf_counter()
    seeds, dmin = [int(np.flatnonzero(P == 17)[0])], np.full(len(P), 1 << 40)
    for _ in range(7):
        s = seeds[-1]
        dmin = np.minimum(dmin, (X - X[s]) ** 2 + (Y - Y[s]) ** 2)
        seeds.append(int(np.argmax(dmin * 10000000 + P)))
    cx, cy = X[seeds], Y[seeds]
    while True:
        q = (((X[:, None] - cx) ** 2 + (Y[:, None] - cy) ** 2) * 16 + np.arange(8)).min(1)
        a = q % 16
        cnt = np.bincount(a, minlength=8)
        nx, ny = np.bincount(a, X, 8).astype(np.int64) // cnt, np.bincount(a, Y, 8).astype(np.int64) // cnt
        if (nx == cx).all() and (ny == cy).all():
            break
        cx, cy = nx, ny
    t = time.perf_counter() - t
    return kmeans_answer(cx, cy, a, B), t


CASES = {"cube": (cube_pdl, cube_torch, cube_reference),
         "flow": (flow_pdl, flow_torch, flow_reference),
         "align": (align_pdl, align_torch, align_reference),
         "graph": (graph_pdl, graph_torch, graph_reference),
         "life": (life_pdl, life_torch, life_reference),
         "chomp": (chomp_pdl, chomp_torch, chomp_reference),
         "kmeans": (kmeans_pdl, kmeans_torch, kmeans_reference)}


def run_case(name, size, system, dev):
    g, t, r = CASES[name]
    fn = {"pdl": g, "PyTorch by hand": t, "reference": r}[system]
    ans, secs = fn(dev, size)
    if secs is None:
        return {"error": "-"}
    ref, _ = r("cpu", size) if system != "reference" else (ans, 0)
    return {"answer": str(ans)[:80], "ok": ans == ref, "seconds": secs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--case", nargs=4)
    a = ap.parse_args()
    if a.case:
        name, size, system, dev = a.case
        print(json.dumps(run_case(name, None if size == "None" else int(size), system, dev)))
        return
    out_jsonl = HERE / "results_gpu_examples.jsonl"
    old = [json.loads(ln) for ln in out_jsonl.read_text().splitlines() if ln] if out_jsonl.exists() else []
    results = []
    for name, sizes in SIZES.items():
        if a.only and name not in a.only:
            continue
        for size in sizes:
            for system, dev in SYSTEMS:
                t = time.perf_counter()
                try:
                    p = subprocess.run([sys.executable, __file__, "--case", name, str(size), system, dev],
                                       capture_output=True, text=True, timeout=a.timeout, cwd=ROOT)
                    lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
                    r = json.loads(lines[-1]) if lines else \
                        {"error": (p.stderr.strip().splitlines() or ["?"])[-1][:120]}
                except subprocess.TimeoutExpired:
                    r = {"error": f"> {a.timeout:.0f} s"}
                r.update(name=name, size=size, system=system, device=dev)
                results.append(r)
                print(f"{name:6} {str(size):5} {system:16} {dev:4} {r.get('seconds', r.get('error'))} "
                      f"ok={r.get('ok')} ({time.perf_counter() - t:.1f} s)", flush=True)
    keep = [r for r in old if not any(r["name"] == n["name"] for n in results)]
    order = list(SIZES)
    results = sorted(keep + results, key=lambda r: (order.index(r["name"]), str(r["size"])))
    out_jsonl.write_text("".join(json.dumps(r) + "\n" for r in results))
    write_md(results)


TITLES = {"cube": "2x2x2 cube, all positions (BFS)", "flow": "RTS flow field, side x side map",
          "align": "Smith-Waterman, read/window pairs", "graph": "Graph500 kernels, R-MAT scale",
          "life": "Game of Life, side x side (stages)", "chomp": "Chomp solved, n x n board (stages)",
          "kmeans": "k-means (k = 8), points per blob (8 blobs; stages)"}


def write_md(results):
    out = ["# Large examples: problems usually solved with GPU assistance", "",
           "Seconds (MPS: the second run, without compilation); ✓: the answer agrees with the",
           "reference (known values, heapq Dijkstra, a Python DP, networkx). The reference's own time",
           "is its Python run. bench/bench_gpu_examples.py; examples/gpu.", "",
           "| problem | size | system | device | s | ok |", "|---|---|---|---|---|---|"]
    for r in results:
        s = f"{r['seconds']:.3f}" if "seconds" in r else r.get("error", "")
        out.append(f"| {TITLES[r['name']]} | {r['size'] if r['size'] is not None else ''} | {r['system']} | "
                   f"{r['device']} | {s} | {'✓' if r.get('ok') else ''} |")
    (HERE / "results_gpu_examples.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
