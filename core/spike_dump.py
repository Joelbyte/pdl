"""M1 spike: dump Vaults moves' evaluated strata - IR (pdl/core_ir.py), inputs, base facts, Python's result -
for `cargo run --release --bin spike DUMP.json`. Usage: python core/spike_dump.py DUMP.json [MOVES]"""
import os, sys, time, collections, json, re
os.environ["PDL_LLM"] = "off"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)   # (the repository)
sys.platform = "emscripten"
import pdl.numpy_torch; sys.modules["torch"] = pdl.numpy_torch
from pathlib import Path
import pdl.engine as E
from pdl import core_ir
from pdl.web.server import Workspace, api
OUT = sys.argv[1]; MOVES = int(sys.argv[2]) if len(sys.argv) > 2 else 3
js = open(ROOT + "/pdl/web/static/view.js").read()
SCENE = json.loads("[" + re.search(r"const SCENE = \[(.*?)\];", js, re.S).group(1) + "]")
ws = Workspace([Path(ROOT) / "examples" / "games", Path(ROOT) / "examples" / "tour"], "cpu")
c, info = api(ws, "POST", "/api/view/open", {}, {"name": "games/vaults/vaults.view"})
sess = ws.sessions[info["id"]]; subs = sess["view"]["subs"]
def req(facts, later):
    c, r = api(ws, "POST", "/api/session/run", {}, {"id": info["id"], "facts": facts, "want": SCENE, "once": info["events"],
               "settle": info["state"], "later": later, "delta": True, "columns": ["cells/5", "swarm_field/5", "swarm_source/4"]})
    assert c == 200, r; return r
def step(k):
    r = req(dict({"pressed": [[k]]} if k else {}, now=[[int(time.time() * 1000) % 10**9]], seed=[[1234]]), True)
    while r.get("later"): r = req({"seed": [[1234]]}, False)
names = {id(sess["engine"]): "view"} | {id(v["engine"]): n for n, v in subs.items() if v["engine"] is not None}
snap, runs, move = {}, [], [None]
def rows(e, p):
    rel = e.rels.get(p)
    if rel is None or not len(rel): return []
    return [int(x) for x in rel.rows.cpu().reshape(-1).tolist()]
def snapshot(e, p):
    rs = rows(e, p)
    key = f"{id(e)}:{p}:{hash(tuple(rs))}"
    if key not in snap:
        snap[key] = {"pred": p, "arity": e.arity.get(p, 1), "rows": rs}
    return key
def reads(ir):
    out = set()
    for r in ir["rules"]:
        for ops in [r["full"]] + [d["ops"] for d in r["deltas"]]:
            for o in ops:
                if "pred" in o: out.add(o["pred"])
    return out
of = E.Engine._eval_stratum
def ev(self, scc, rules):
    if move[0] is None: return of(self, scc, rules)
    try: ir, why = core_ir.stratum_ir(self, scc, rules), None
    except core_ir.Unsupported as x: ir, why = None, str(x)
    own = {p: {"arity": self.arity.get(p, 1), "rows": rows(self, p)} for p in scc} if ir else {}
    inputs = {p: snapshot(self, p) for p in reads(ir) - set(scc)} if ir else {}
    off = self.symbols.off; b = self.small_first_strata
    t = time.perf_counter()
    try: return of(self, scc, rules)
    finally:
        dt = time.perf_counter() - t
        runs.append({"move": move[0], "engine": names.get(id(self), "?"), "scc": list(scc), "ir": ir, "why": why, "off": off,
                     "inputs": inputs, "own": own, "py_s": dt, "path": "small" if self.small_first_strata > b else "tensor",
                     "expect": {p: rows(self, p) for p in scc} if ir else {}})
E.Engine._eval_stratum = ev
step(None); step("enter")
for k in ["arrowright", "arrowleft"] * 2: step(k)
for m, k in enumerate((["arrowright", "arrowleft"] * MOVES)[:MOVES]):
    move[0] = m; step(k)
json.dump({"moves": MOVES, "snap": snap, "runs": runs}, open(OUT, "w"))
n = len(runs); ok = sum(r["ir"] is not None for r in runs)
print(f"{n / MOVES:.0f} strata a move, {ok / MOVES:.0f} with IR; python ms a move: all {1000 * sum(r['py_s'] for r in runs) / MOVES:.2f},"
      f" IR'd {1000 * sum(r['py_s'] for r in runs if r['ir']) / MOVES:.2f}")
why = collections.Counter(); wt = collections.Counter()
for r in runs:
    if r["why"]: why[r["why"]] += 1; wt[r["why"]] += r["py_s"]
for k, v in wt.most_common(20): print(f"  {1000 * v / MOVES:6.2f} ms  x{why[k] / MOVES:.1f}  {k}")
