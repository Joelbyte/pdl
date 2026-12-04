// worker.js - pdl in the browser, for the static site (pdl web --export; GitHub Pages).
//
// Loads Pyodide (CPython compiled to WebAssembly) and NumPy, unpacks pdl.zip (pdl's Python
// package and the example programs, written by the export) and answers the pages' API calls
// with the same function the server uses (pdl/web/server.py: api), on pdl/numpy_torch.py in
// place of PyTorch. Messages in: {init: {root, pyodide, roots}}, then {id, method, path, query,
// body}; out: {status: text} while loading, {ready: true} or {failed: text}, and
// {id, code, body} per call.
"use strict";
let py = null, handle = null, queue = [];

async function init({ root, pyodide, roots }) {
  postMessage({ status: "loading Python (Pyodide)…" });
  importScripts(pyodide + "pyodide.js");
  py = await loadPyodide({ indexURL: pyodide });
  postMessage({ status: "loading NumPy…" });
  await py.loadPackage("numpy");
  // pdl's Rust core for Pyodide (core/, built by the site's workflow), if the site has it: the
  // tuple path in WebAssembly - without it, the same in Python (pdl/small.py)
  try {
    const got = await fetch(root + "pdl_core.json");
    if (got.ok) {
      postMessage({ status: "loading pdl's core…" });
      await py.loadPackage(new URL(root + (await got.json()).wheel, self.location.href).href);
    }
  } catch (err) {
    console.warn("pdl: no Rust core, the tuple path in Python", err);
  }
  postMessage({ status: "loading pdl…" });
  const zip = await (await fetch(root + "pdl.zip")).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/pdl" });
  py.globals.set("ROOTS", py.toPy(roots));
  py.runPython(`
import gc, json, os, sys
sys.path.insert(0, "/pdl")
# (the collector less often: the engine keeps tens of thousands of small tuples - its host copies
# of relations, pdl/small.py - which each young collection would scan again; a fifth off a step)
gc.set_threshold(50000, 20, 20)
import pdl.numpy_torch
sys.modules["torch"] = pdl.numpy_torch          # (no PyTorch in the browser: NumPy instead)
from pdl.web.server import Workspace, api
os.chdir("/pdl")
WS = Workspace([os.path.join("/pdl", r) for r in ROOTS], "cpu")

def handle(method, path, query, body):
    import time
    t0 = time.perf_counter()
    code, obj = api(WS, method, path, json.loads(query), json.loads(body))
    t1 = time.perf_counter()
    out = json.dumps({"code": code, "body": obj}, allow_nan=False, default=str)
    return out[:-1] + ', "t": [%.3f, %.3f]}' % ((t1 - t0) * 1000, (time.perf_counter() - t1) * 1000)
`);
  handle = py.globals.get("handle");
}

onmessage = async (e) => {
  const m = e.data;
  if (m.init) {
    try {
      await init(m.init);
      postMessage({ ready: true });
    } catch (err) {
      postMessage({ failed: String(err && err.message || err) });
    }
    return;
  }
  const t0 = performance.now();
  const r = handle(m.method, m.path, JSON.stringify(m.query || {}), JSON.stringify(m.body || {}));
  const t1 = performance.now();
  const out = JSON.parse(r);
  // (the times a step spends here, for the page's ?perf=1 meter: Python's work (api), its answer
  // turned into JSON there (dumps), the whole call into Python (handle) and the JSON read back)
  const t = { api: out.t[0], dumps: out.t[1], handle: t1 - t0, parse: performance.now() - t1 };
  postMessage({ id: m.id, code: out.code, body: out.body, t });
};
