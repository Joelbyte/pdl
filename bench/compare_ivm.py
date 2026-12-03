"""Every example page driven as bench/audit_views.py drives it, twice - incremental strata on
(PDL_IVM=1) and off (PDL_IVM=0) - and after every step, what the page shows and every relation
of every engine (the view's, the programs' beside) compared. Floats are compared to 4
significant digits (a sum taken again in another order rounds differently).

    python bench/compare_ivm.py [--only gpu/llm/llm.view ...] [--steps 60] [--flag PDL_MEMO]

(--flag: another of the engine's switches, compared on and off the same way.)

Prints each view's first difference (none: "same"), and how many strata were brought up to
date incrementally."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EX = ROOT / "examples"


def _norm(v):
    if isinstance(v, float):
        return float(f"{v:.4g}")
    if isinstance(v, (list, tuple)):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in sorted(v.items())}
    return v


def _digest(x) -> str:
    return hashlib.blake2b(json.dumps(_norm(x), sort_keys=True, default=str).encode(), digest_size=8).hexdigest()


def engines(ws):
    for sid, s in ws.sessions.items():
        yield "view", s["engine"]
        for nm, sub in s.get("view", {}).get("subs", {}).items():
            yield nm, sub["engine"]


def relations(e, big=20000):
    out = {}
    for p, rel in sorted(e.rels.items()):
        if "@" in p:
            continue
        n = len(rel)
        out[p] = (n, _digest(sorted(json.dumps(_norm(list(t)), default=str) for t in e.tuples(p))) if n <= big else None)
    return out


def trace(name, folder, steps):
    """(run in a process of its own) the audit's steps, each with its digests"""
    sys.path.insert(0, str(HERE))
    import audit_views as A
    from pdl.web import server
    adv = server.Workspace._advance
    # (a program's steps a tick: as many as it asks for, not as many as fit in its time - the
    # same steps both ways)
    server.Workspace._advance = staticmethod(lambda sub, most, ms: adv(sub, most, 1e12))
    log = []
    orig = A.Page.step

    def step(self, kind, events, later=True):
        n0 = len(self.log)
        a = orig(self, kind, events, later=False)   # (no deferral: the same steps both ways)
        for k, v in self.A.items():   # (rows in one order both ways: the controls picked from them too)
            if isinstance(v, list):
                self.A[k] = sorted(v, key=lambda x: json.dumps(_norm(x), default=str))
        rels, ivm = {}, 0
        for nm, e in engines(self.ws):
            rels[nm] = relations(e)
            ivm += getattr(e, "ivm_strata", 0)
        scene = {k: sorted(json.dumps(_norm(x), default=str) for x in v) if isinstance(v, list) else v
                 for k, v in self.A.items()}
        log.append({"kind": kind, "events": events, "error": self.log[n0]["error"] if len(self.log) > n0 else None,
                    "scene": _digest(scene), "rels": rels, "ivm": ivm, "ms": self.log[n0]["ms"] if len(self.log) > n0 else 0})
        return a
    A.Page.step = step
    A.audit(name, folder, steps)
    return log[1:]   # (not the warm-up's)


def run(spec, steps, ivm, timeout, flag="PDL_IVM"):
    folder, name = spec.split("/", 1)
    code = (f"import sys, json; sys.path.insert(0, {str(HERE)!r}); import compare_ivm as C; "
            f"print('@@' + json.dumps(C.trace({name!r}, {folder!r}, {steps})))")
    env = dict(os.environ, **{flag: "1" if ivm else "0"})
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=timeout, cwd=ROOT, env=env)
    line = [ln for ln in out.stdout.splitlines() if ln.startswith("@@")]
    if not line:
        raise RuntimeError((out.stderr or out.stdout)[-800:])
    return json.loads(line[-1][2:])


def compare(a, b):
    """The first difference of two traces, or None."""
    for i, (x, y) in enumerate(zip(a, b)):
        if x["kind"] != y["kind"] or x["events"] != y["events"]:
            return f"step {i}: different steps ({x['kind']} / {y['kind']})"
        if (x["error"] is None) != (y["error"] is None):
            return f"step {i} {x['kind']}: error {x['error']} / {y['error']}"
        if x["rels"] != y["rels"]:
            for nm in x["rels"]:
                rx, ry = x["rels"][nm], y["rels"].get(nm, {})
                bad = [p for p in rx if rx[p] != ry.get(p)]
                if bad:
                    return f"step {i} {x['kind']} {json.dumps(x['events'])[:80]}: {nm}: " + \
                        ", ".join(f"{p} {rx[p][0]}/{ry.get(p, (None,))[0]}" for p in bad[:6])
        if x["scene"] != y["scene"]:
            return f"step {i} {x['kind']}: the scene differs"
    if len(a) != len(b):
        return f"{len(a)} / {len(b)} steps"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--flag", default="PDL_IVM")
    args = ap.parse_args()
    specs = sorted(f"{p.parent.parent.name}/{p.parent.name}/{p.name}" for p in EX.glob("*/*/*.view"))   # (group/example/page)
    if args.only:
        specs = [s for s in specs if any(s == o or s.startswith(o.rstrip("/") + "/") for o in args.only)]
    bad = 0
    for s in specs:
        t = time.perf_counter()
        try:
            a, b = run(s, args.steps, True, args.timeout, args.flag), run(s, args.steps, False, args.timeout, args.flag)
            d = compare(a, b)
            ms = lambda tr: sum(x["ms"] for x in tr)
            print(f"{s}: {d or 'same'} ({len(a)} steps, {sum(x['ivm'] for x in a)} incremental strata; "
                  f"{ms(a):.0f} ms against {ms(b):.0f}; {time.perf_counter() - t:.0f} s)", flush=True)
            bad += d is not None
        except Exception as ex:
            print(f"{s}: CRASH {str(ex)[-400:]}", flush=True)
            bad += 1
    print(f"{bad} of {len(specs)} differ")


if __name__ == "__main__":
    main()
