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
  postMessage({ status: "loading pdl…" });
  const zip = await (await fetch(root + "pdl.zip")).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/pdl" });
  py.globals.set("ROOTS", py.toPy(roots));
  py.runPython(`
import json, os, sys
sys.path.insert(0, "/pdl")
import pdl.numpy_torch
sys.modules["torch"] = pdl.numpy_torch          # (no PyTorch in the browser: NumPy instead)
from pdl.web.server import Workspace, api
os.chdir("/pdl")
WS = Workspace([os.path.join("/pdl", r) for r in ROOTS], "cpu")

def handle(method, path, query, body):
    code, obj = api(WS, method, path, json.loads(query), json.loads(body))
    return json.dumps({"code": code, "body": obj}, allow_nan=False, default=str)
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
  const r = handle(m.method, m.path, JSON.stringify(m.query || {}), JSON.stringify(m.body || {}));
  const out = JSON.parse(r);
  postMessage({ id: m.id, code: out.code, body: out.body });
};
